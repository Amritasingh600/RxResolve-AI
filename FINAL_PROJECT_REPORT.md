# RxResolveAI — Final Project Report

**Report date:** November 26, 2026  
**Deployment target:** Frontend on Vercel; backend on Render  
**Project status:** Core application implemented; production integration requires live configuration verification

## 1. Executive summary

RxResolveAI is a web-based administrative decision-support application for tracking prescription claim rejections and preparing prior-authorization (PA) documentation. It combines a React frontend with a FastAPI backend and supports case management, document extraction, rejection analysis, policy search, and human-reviewed PA drafts.

The application is feature-complete as an educational/demo MVP. Recent backend work upgraded policy retrieval toward semantic vector search and improved classifier capabilities. During final verification, an indentation regression in the latest policy-search edit was corrected. The backend test suite and frontend production build now pass locally.

Vercel and Render are the intended hosting platforms for this report. Their live deployment status, service URLs, environment variables, and end-to-end connectivity were not independently verified from this repository checkout.

## 2. Project objectives and scope

The system is intended to help pharmacy and clinic administrative staff organize claim rejections and prepare next steps. It does not diagnose, prescribe, make clinical coverage decisions, submit claims, or send PA requests to insurers. Analysis and generated documents require authorized human review.

The repository uses fictional sample policies and synthetic demo records. It is not designed or approved for real patient data or production healthcare operations.

## 3. Implemented functionality

- **Authentication:** Local login sessions with PBKDF2-SHA256 password hashing and bearer tokens.
- **Case management:** Create, edit, search, filter, view, and delete rejection cases; track status changes and history.
- **Dashboard:** Display case totals, statuses, categories, and recent activity.
- **Document intake:** Upload PDF, DOCX, or TXT notices, extract text and supported fields, and associate documents with cases.
- **Rejection analysis:** Classify cases into eight categories and provide confidence, explanations, missing information, and suggested administrative next steps.
- **Policy discovery:** Search sample policy documents and display matching excerpts. The current implementation builds dense embeddings, uses cosine similarity, supports optional SentenceTransformers/ChromaDB integrations, and includes a lightweight NumPy fallback.
- **Prior authorization support:** Generate an editable draft letter and checklist; staff can update and save them.
- **Frontend experience:** Responsive React/Vite single-page application with landing, login, dashboard, case, policy, and PA workflows, plus light/dark themes.
- **Human review safeguards:** Guidance and generated documents are explicitly for review; there is no payer submission integration.

## 4. Architecture and deployment model

| Layer | Technology | Intended hosting |
|---|---|---|
| Frontend | React 18, Vite 5, React Router | Vercel |
| API | FastAPI, Pydantic, SQLAlchemy | Render |
| Database | SQLite | Requires persistent storage on Render if data must survive service restarts/redeploys |
| Policy retrieval | Dense embeddings and cosine similarity, with lightweight fallback | Runs in the backend |
| Optional language model | Local Ollama integration with rule/template fallback | Not automatically provided by Vercel or Render |

### Production integration items to verify

The checked-in frontend calls relative `/api/...` paths. Its Vite proxy to `localhost:8000` is for local development and does not itself route production requests from Vercel to Render. The backend CORS allowlist currently names only local development origins. Before relying on the hosted application, verify that one of these arrangements is in place:

1. Configure a Vercel rewrite/proxy from `/api/*` to the Render API; or
2. Configure a production API base URL in the frontend and allow the deployed Vercel origin in backend CORS.

No Vercel or Render deployment manifests, production API URL, or live health-check result were found in the repository review. This does not rule out dashboard-side configuration; it means deployment connectivity cannot be confirmed from source alone.

Also verify that Render uses durable storage for the SQLite database (or migrate to a managed database), that demo seeding is disabled where appropriate, and that secrets and allowed origins are configured as platform environment variables.

## 5. Final code changes and recent engineering work

- Recent commits record upgrades to the rejection classifier and policy-search implementation.
- Policy search now supports paragraph-level chunks, embedding generation, cosine ranking, index refresh when policy files change, and a lightweight mode controlled by `RXRESOLVE_LIGHTWEIGHT`.
- Final verification found incorrect indentation in `_load_model` and `_init_chroma` in `backend/policy_search.py`, preventing the module from importing. The method bodies were re-indented; no unrelated behavior was changed.
- No Vercel/Render source configuration or deployment URLs were added as part of this report.

## 6. Progress and completion status

| Area | Status |
|---|---|
| Core case, dashboard, document, analysis, policy, and PA workflows | Implemented |
| Frontend theme and responsive application views | Implemented |
| Backend policy-search import regression | Fixed and syntax-checked |
| Backend automated tests | 55 passed |
| Frontend production build | Successful |
| Vercel-to-Render connectivity | Not verified from this checkout |
| Production database durability and operational controls | Must be confirmed/configured for the selected Render plan |
| Suitability for real patient information | Not suitable; this is a demo project |

The project is therefore **feature-complete as an MVP/demo**, but **production deployment readiness is conditional** on confirming cross-origin/API routing, persistent storage, environment configuration, and live service health.

## 7. Verification performed

- `python -m py_compile backend\policy_search.py` — passed.
- `python -m pytest -q` from `backend` — **55 passed**, with one Starlette/httpx deprecation warning.
- `npm run build` from `frontend` — passed; Vite transformed 56 modules and generated the production bundle.

These are local checks only; they do not prove that the Vercel and Render services are deployed or communicating successfully.

## 8. Recommended next steps

1. Confirm the production API URL and Vercel routing strategy; verify login and authenticated API requests from the deployed site.
2. Configure backend CORS for the exact deployed frontend origin if requests are cross-origin.
3. Use durable database storage and validate persistence across Render restarts/redeployments.
4. Disable demo seeding and replace demo credentials for any non-demo environment; keep credentials and service configuration in platform secrets/environment variables.
5. Test upload, policy retrieval, case updates, and health checks end-to-end on the hosted services.
6. Do not process real patient information until appropriate security, privacy, access-control, encryption, audit, and compliance requirements have been independently addressed.

