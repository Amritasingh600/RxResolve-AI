import { useEffect, useRef, useState } from "react";
import { matchPath, useLocation } from "react-router-dom";
import { api } from "../services/api.js";

const QUICK_ACTIONS = [
  "Explain this rejection",
  "Find policy for this case",
  "Help with PA letter",
  "How do I use this app?",
];

const MAX_MESSAGE_CHARS = 1000;
const MAX_HISTORY_ITEMS = 10;

const WELCOME_MESSAGE = {
  id: "welcome",
  role: "assistant",
  content:
    "Hi! I can help explain a case rejection, search sample policies, suggest wording for PA drafts, or answer questions about how to use RxResolveAI.",
  sources: [],
  mode: "help",
};

export default function ChatWidget() {
  const { pathname } = useLocation();
  const caseMatch = matchPath("/cases/:id", pathname) || matchPath("/pa/:id", pathname);
  const rawCaseId = caseMatch?.params?.id;
  const caseId = rawCaseId && /^\d+$/.test(rawCaseId) ? Number(rawCaseId) : null;

  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copiedId, setCopiedId] = useState(null);

  const toggleBtnRef = useRef(null);
  const inputRef = useRef(null);
  const messagesEndRef = useRef(null);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, open]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event) {
      if (event.key === "Escape") {
        setOpen(false);
        toggleBtnRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  async function sendMessage(rawText) {
    const text = (rawText ?? input).trim();
    if (!text || loading) return;
    if (text.length > MAX_MESSAGE_CHARS) {
      setError(`Message must be ${MAX_MESSAGE_CHARS} characters or fewer.`);
      return;
    }

    const userMsg = { id: `u-${Date.now()}`, role: "user", content: text };
    const historyToSend = messages
      .filter((m) => m.id !== "welcome")
      .slice(-MAX_HISTORY_ITEMS)
      .map(({ role, content }) => ({ role, content }));

    setMessages((prev) => [...prev, userMsg]);
    if (rawText === undefined) setInput("");
    setError("");
    setLoading(true);

    try {
      const data = await api.sendChat(text, caseId, historyToSend);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: data.reply,
          sources: data.sources || [],
          mode: data.mode,
        },
      ]);
    } catch (err) {
      setError(err.message || "Unable to reach the assistant right now.");
    } finally {
      setLoading(false);
    }
  }

  function handleFormSubmit(event) {
    event.preventDefault();
    sendMessage();
  }

  function handleKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  }

  async function handleCopy(msg) {
    try {
      await navigator.clipboard.writeText(msg.content);
      setCopiedId(msg.id);
      setTimeout(() => setCopiedId((curr) => (curr === msg.id ? null : curr)), 2000);
    } catch {
      setError("Could not copy automatically. Select the text and copy manually.");
    }
  }

  function handleClear() {
    setMessages([WELCOME_MESSAGE]);
    setError("");
  }

  return (
    <div className="chat-widget-root">
      {open && (
        <section
          className="chat-panel"
          role="dialog"
          aria-label="RxResolveAI administrative assistant"
          aria-modal="false"
        >
          <header className="chat-panel-header">
            <div className="chat-header-title">
              <span className="chat-avatar" aria-hidden="true">Rx</span>
              <div>
                <div className="chat-title">Administrative Assistant</div>
                <div className="chat-subtitle">Policy, case &amp; PA support</div>
              </div>
            </div>
            <div className="chat-header-actions">
              {caseId !== null && (
                <span className="chat-context-chip" title={`Grounded in Case #${caseId}`}>
                  Case #{caseId} context
                </span>
              )}
              <button
                type="button"
                className="chat-icon-btn"
                onClick={handleClear}
                title="Clear conversation"
                aria-label="Clear conversation"
              >
                ↺
              </button>
              <button
                type="button"
                className="chat-icon-btn"
                onClick={() => {
                  setOpen(false);
                  toggleBtnRef.current?.focus();
                }}
                title="Close assistant (Esc)"
                aria-label="Close assistant"
              >
                ✕
              </button>
            </div>
          </header>

          <div className="chat-disclaimer" role="note">
            AI-generated guidance for administrative use. Review before acting.
          </div>

          <div className="chat-messages" aria-live="polite" aria-label="Chat messages">
            {messages.map((msg) => (
              <div key={msg.id} className={`chat-bubble-row ${msg.role}`}>
                <div className={`chat-bubble ${msg.role}`}>
                  <div className="chat-bubble-text pre-line">{msg.content}</div>

                  {msg.role === "assistant" && msg.mode === "pa" && (
                    <div className="chat-bubble-actions">
                      <button
                        type="button"
                        className="chat-copy-btn"
                        onClick={() => handleCopy(msg)}
                        aria-label="Copy PA suggestion"
                      >
                        {copiedId === msg.id ? "Copied" : "Copy"}
                      </button>
                    </div>
                  )}

                  {msg.role === "assistant" && msg.sources?.length > 0 && (
                    <div className="chat-sources" aria-label="Sources">
                      {msg.sources.map((src, idx) => (
                        <span key={`${msg.id}-src-${idx}`} className="chat-source-chip">
                          {src}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="chat-bubble-row assistant">
                <div className="chat-bubble assistant chat-typing" aria-label="Assistant is typing">
                  <span className="typing-dot" />
                  <span className="typing-dot" />
                  <span className="typing-dot" />
                </div>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {error && (
            <div className="chat-error" role="alert">
              <span>{error}</span>
              <button type="button" className="chat-error-close" onClick={() => setError("")} aria-label="Dismiss error">
                ✕
              </button>
            </div>
          )}

          <div className="chat-quick-actions" aria-label="Quick prompts">
            {QUICK_ACTIONS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                className="chat-quick-chip"
                disabled={loading}
                onClick={() => sendMessage(prompt)}
              >
                {prompt}
              </button>
            ))}
          </div>

          <form className="chat-input-form" onSubmit={handleFormSubmit}>
            <textarea
              ref={inputRef}
              className="chat-input"
              rows={1}
              maxLength={MAX_MESSAGE_CHARS}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={caseId ? `Ask about Case #${caseId}, policies, or PA...` : "Ask about sample policies or how to use the app..."}
              aria-label="Message to administrative assistant"
              disabled={loading}
            />
            <button
              type="submit"
              className="btn btn-primary chat-send-btn"
              disabled={loading || !input.trim()}
              aria-label="Send message"
            >
              Send
            </button>
          </form>
        </section>
      )}

      <button
        ref={toggleBtnRef}
        type="button"
        className={`chat-launcher ${open ? "open" : ""}`}
        onClick={() => setOpen((prev) => !prev)}
        aria-label={open ? "Close administrative assistant" : "Open administrative assistant"}
        aria-expanded={open}
      >
        <span className="chat-launcher-icon" aria-hidden="true">{open ? "✕" : "💬"}</span>
        <span className="chat-launcher-label">{open ? "Close" : "Assistant"}</span>
      </button>
    </div>
  );
}
