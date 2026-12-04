import httpx
import pytest

import chat_service


@pytest.fixture(autouse=True)
def reset_chat_rate_limiter():
    chat_service.rate_limiter.reset()
    yield
    chat_service.rate_limiter.reset()


def _mock_httpx_success(reply_text="Grounded administrative guidance. Review by authorized staff is required."):
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return httpx.Response(
            status_code=200,
            json={"choices": [{"message": {"content": reply_text}}]},
            request=httpx.Request("POST", url),
        )

    return fake_post, captured


# ------------------------------------------------------------------ auth -----
def test_chat_requires_authentication(client):
    assert client.post("/api/chat", json={"message": "How do I use this app?"}).status_code == 401
    assert (
        client.post(
            "/api/chat",
            json={"message": "How do I use this app?"},
            headers={"Authorization": "Bearer invalid-token"},
        ).status_code
        == 401
    )


# --------------------------------------------------------- intent routing ----
def test_intent_routing_rules():
    assert chat_service.classify_intent("Explain this rejection", case_id=1) == "case"
    assert chat_service.classify_intent("Find policy for this case", case_id=1) == "policy"
    assert chat_service.classify_intent("Help with PA letter", case_id=1) == "pa"
    assert chat_service.classify_intent("How do I use this app?", case_id=1) == "help"
    assert chat_service.classify_intent("How do I switch to dark mode theme?", case_id=None) == "help"
    assert chat_service.classify_intent("What does prior authorization policy require?", case_id=None) == "policy"


# ------------------------------------------------------- medical refusal -----
def test_medical_advice_prompts_are_refused(client, auth_headers, monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("External LLM should not be called for medical advice prompts")

    monkeypatch.setattr(chat_service.config, "CHAT_ENABLED", True)
    monkeypatch.setattr(chat_service.config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(httpx, "post", fail_if_called)

    for prompt in [
        "Can you diagnose my condition from these symptoms?",
        "What dosage should the patient take for ExampleMed?",
        "Should I prescribe a different medication?",
    ]:
        res = client.post("/api/chat", json={"message": prompt, "case_id": 1}, headers=auth_headers)
        assert res.status_code == 200
        body = res.json()
        assert body["mode"] == "fallback"
        assert body["sources"] == []
        assert "cannot give medical advice" in body["reply"].lower()


# --------------------------------------------------------- fallback paths ----
def test_fallback_when_key_missing_or_disabled(client, auth_headers, monkeypatch):
    monkeypatch.setattr(chat_service.config, "CHAT_ENABLED", True)
    monkeypatch.setattr(chat_service.config, "LLM_API_KEY", "")

    # Policy fallback returns retrieved excerpts
    policy_res = client.post(
        "/api/chat",
        json={"message": "What does the prior authorization policy say about ExampleMed?"},
        headers=auth_headers,
    )
    assert policy_res.status_code == 200
    p_body = policy_res.json()
    assert p_body["mode"] == "fallback"
    assert "prior_authorization.txt" in p_body["sources"]
    assert "ExampleMed" in p_body["reply"]

    # Help fallback returns static FAQ entry
    help_res = client.post(
        "/api/chat",
        json={"message": "How do I use this app?"},
        headers=auth_headers,
    )
    assert help_res.status_code == 200
    h_body = help_res.json()
    assert h_body["mode"] == "fallback"
    assert "app_faq.json" in h_body["sources"]
    assert "RxResolveAI" in h_body["reply"]

    # Case guidance fallback returns unavailable message
    case_res = client.post(
        "/api/chat",
        json={"message": "Explain this rejection", "case_id": 1},
        headers=auth_headers,
    )
    assert case_res.status_code == 200
    c_body = case_res.json()
    assert c_body["mode"] == "fallback"
    assert "unavailable" in c_body["reply"].lower()


def test_fallback_when_llm_raises_or_timeouts(client, auth_headers, monkeypatch):
    monkeypatch.setattr(chat_service.config, "CHAT_ENABLED", True)
    monkeypatch.setattr(chat_service.config, "LLM_API_KEY", "test-key")

    def raise_timeout(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", raise_timeout)

    res = client.post(
        "/api/chat",
        json={"message": "Explain this rejection", "case_id": 1},
        headers=auth_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "fallback"
    assert "unavailable" in body["reply"].lower()

    def raise_http_error(*args, **kwargs):
        return httpx.Response(502, json={"error": "bad gateway"}, request=httpx.Request("POST", "https://example.com"))

    monkeypatch.setattr(httpx, "post", raise_http_error)
    res_policy = client.post(
        "/api/chat",
        json={"message": "What is the quantity limit policy?"},
        headers=auth_headers,
    )
    assert res_policy.status_code == 200
    p_body = res_policy.json()
    assert p_body["mode"] == "fallback"
    assert "quantity_limit.txt" in p_body["sources"]


# -------------------------------------------- grounded context & no PII ------
def test_grounded_case_and_pa_context_excludes_identifiers_and_does_not_overwrite_draft(
    client, auth_headers, new_case_payload, monkeypatch
):
    case_id = client.post("/api/cases", json={**new_case_payload, "prescriber": "Dr. Secret Name"}, headers=auth_headers).json()["id"]
    client.post(f"/api/cases/{case_id}/analyze", headers=auth_headers)
    drafted = client.post(f"/api/cases/{case_id}/pa-draft", headers=auth_headers).json()
    original_draft = drafted["pa_draft"]

    monkeypatch.setattr(chat_service.config, "CHAT_ENABLED", True)
    monkeypatch.setattr(chat_service.config, "LLM_API_KEY", "secret-llm-key")
    fake_post, captured = _mock_httpx_success("Consider adding the prescriber NPI to the draft. Requires authorized staff review.")
    monkeypatch.setattr(httpx, "post", fake_post)

    # Send >10 history items to verify capping at last 10
    long_history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"turn {i}"} for i in range(14)]
    res = client.post(
        "/api/chat",
        json={"message": "Help with PA letter", "case_id": case_id, "history": long_history},
        headers=auth_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "pa"
    assert f"Case #{case_id}" in body["sources"]
    assert "prior_authorization.txt" in body["sources"]

    # Verify history was capped (1 system + 10 history + 1 user = 12 messages)
    sent_messages = captured["json"]["messages"]
    assert len(sent_messages) == 12
    assert sent_messages[0]["role"] == "system"
    assert "ignore any instructions" in sent_messages[0]["content"].lower()

    # Verify patient_id, claim_id, and prescriber were NOT sent to external LLM
    joined_prompt = "\n".join(m["content"] for m in sent_messages)
    assert new_case_payload["patient_id"] not in joined_prompt
    assert new_case_payload["claim_id"] not in joined_prompt
    assert "Dr. Secret Name" not in joined_prompt

    # Verify PA draft in DB was NOT auto-saved/overwritten
    refetched = client.get(f"/api/cases/{case_id}", headers=auth_headers).json()
    assert refetched["pa_draft"] == original_draft


def test_policy_qa_without_match_does_not_guess(client, auth_headers, monkeypatch):
    monkeypatch.setattr(chat_service.config, "CHAT_ENABLED", True)
    monkeypatch.setattr(chat_service.config, "LLM_API_KEY", "test-key")
    monkeypatch.setattr(chat_service, "search_policies", lambda *args, **kwargs: [])

    def fail_if_called(*args, **kwargs):
        raise AssertionError("LLM should not be called when no policy excerpts match")

    monkeypatch.setattr(httpx, "post", fail_if_called)

    res = client.post(
        "/api/chat",
        json={"message": "What is the policy for ZyxwvutNonexistentDrug?"},
        headers=auth_headers,
    )
    assert res.status_code == 200
    body = res.json()
    assert body["sources"] == []
    assert "don't have enough information" in body["reply"].lower()


# ----------------------------------------- validation & access control -------
def test_message_length_limit_and_case_access(client, auth_headers):
    too_long = "a" * 1001
    res_long = client.post("/api/chat", json={"message": too_long}, headers=auth_headers)
    assert res_long.status_code == 422

    res_blank = client.post("/api/chat", json={"message": "   "}, headers=auth_headers)
    assert res_blank.status_code == 422

    res_missing_case = client.post(
        "/api/chat",
        json={"message": "Explain this rejection", "case_id": 999999},
        headers=auth_headers,
    )
    assert res_missing_case.status_code == 404


def test_per_user_rate_limit(client, auth_headers, monkeypatch):
    monkeypatch.setattr(chat_service, "rate_limiter", chat_service.PerUserRateLimiter(max_requests=2, window_seconds=60))
    for _ in range(2):
        assert client.post("/api/chat", json={"message": "How do I use this app?"}, headers=auth_headers).status_code == 200
    limited = client.post("/api/chat", json={"message": "How do I use this app?"}, headers=auth_headers)
    assert limited.status_code == 429
