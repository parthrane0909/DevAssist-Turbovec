# DevAssist Chatbot

**DevAssist Chatbot 1.0** — a polished, modern, **programming-only** AI
assistant with Retrieval-Augmented Generation (RAG). Upload technical
documentation, ask programming questions, and get **streamed** answers grounded
in your own files.

**Central upgrade:** **FAISS is replaced by [TurboVec](https://pypi.org/project/turbovec/)**
(`turbovec.IdMapIndex`, `dim=384`, `bit_width=4`, in-memory, transient).
Everything else preserves the documented DevAssist contracts.

**Stack:** Vue 3 (Composition API, TS) + Vite + TailwindCSS 4 + Pinia ·
FastAPI (async) + Pydantic v2 + Uvicorn · NumPy · sentence-transformers
`all-MiniLM-L6-v2` (384-dim, local, `normalize_embeddings=True`) ·
**TurboVec `IdMapIndex` (4-bit, in-memory)** · **Groq Cloud API** (streaming)
· `pypdf` · native WebSocket · markdown-it + highlight.js + DOMPurify.

See [`REQUIREMENTS.md`](REQUIREMENTS.md) (source of truth) and
[`PLAN.md`](PLAN.md) (architecture + decision log + progress).

---

## Features

- Upload **PDF / TXT / Markdown** (`.pdf`,`.txt`,`.md`), **5 MB** limit,
  content validation, corrupted-file + empty handling, **no partial indexing**.
- Text extraction → **500-char chunks / 50 overlap** → local 384-dim embeddings.
- **TurboVec** 4-bit in-memory vector store; **top-3** retrieval; optional
  **exact filename filter**; `get_file_list`; `clear`; **safe full atomic
  rebuild** preserving all vectors; per-session; **no FAISS**.
- **RAG** + **programming-only guardrail**; retrieved docs are untrusted and
  cannot override policy; source filenames in context.
- **Groq** streaming; `GROQ_MODEL`; **HTTP 429** →
  `"Traffic is high. Please wait 10 seconds before asking again."`; typed,
  secret-free errors. `mock` provider for offline dev/tests.
- **WebSocket `/ws/chat`** streaming protocol; disconnection/invalid/Groq/
  interrupted handling; no secrets.
- **Transient storage** — restart clears everything; no DB; no persistence.
- **Async**; CPU work off event loop; locked index mutation; **lifespan**.
- **Dark futuristic** responsive UI; **monochromatic glassmorphism**;
  **real Canvas 2D + requestAnimationFrame 3D particle-wave background**
  (exact provided image underlay, reduced-motion safe, performant);
  **Josefin Sans**; larger typography; centralized animated button system; original SVG brand + favicon; reusable motion system; sidebar; welcome; glass composer;
  programming quick actions; markdown + syntax-highlighted code + copy;
  streaming cursor; sources; knowledge; frontend-only history; reduced-motion;
  a11y. No fake controls.

---

## Technology stack

| | |
|---|---|
| Backend | Python **3.12**, FastAPI, Uvicorn, Pydantic v2, NumPy, python-multipart |
| RAG | sentence-transformers `all-MiniLM-L6-v2`, 384-dim, local, normalized |
| Vector | **TurboVec `IdMapIndex`** `dim=384` `bit_width=4`, in-memory (**no FAISS**) |
| LLM | **Groq Cloud** `groq` SDK, streaming, `GROQ_MODEL`, 429 handling |
| PDF | **pypdf** |
| Frontend | Vue 3 + TypeScript + Vite 6 + TailwindCSS 4 + Pinia + native WebSocket |
| Markdown | markdown-it + highlight.js + DOMPurify |
| Tests | pytest + pytest-asyncio + httpx; Vitest + @vue/test-utils + jsdom |
| Lint | Ruff (backend), ESLint (frontend) |

---

## Prerequisites

- **Python 3.12** (3.11+ if the pinned set is re-verified)
- **Node.js 20 LTS** + npm
- (Optional) **Groq API key** for live mode; otherwise `LLM_PROVIDER=mock`.
- The embedding model `all-MiniLM-L6-v2` is downloaded once on first run
  (~90 MB) and cached; offline afterwards.

---

## Installation

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt   # pinned, verified
cp -n .env.example .env              # then edit; never commit .env
```

### Frontend

```bash
cd frontend
npm install                          # uses package-lock.json
cp -n .env.example .env              # VITE_API_BASE_URL (no secrets)
```

---

## Environment configuration

### Backend `backend/.env` (git-ignored; `.env.example` template)

| Variable | Default | Notes |
|---|---|---|
| `LLM_PROVIDER` | `mock` (code) | `groq` (live) or `mock`. `.env.example` ships `groq`. **Groq mode requires `GROQ_API_KEY`; fails fast; never silently falls back to mock.** |
| `GROQ_API_KEY` | — | **Required for `groq`.** Backend-only; never sent to browser; never logged. |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Preserved existing model; env-overridable. See REQUIREMENTS `OPEN-003`. |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Local; 384-dim. |
| `VECTOR_STORE` | `turbovec` | TurboVec `IdMapIndex`; FAISS removed. |
| `MAX_FILE_SIZE_MB` | `5` | 5 MiB; actual byte size enforced. |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `500` / `50` | Exact; mandatory. |
| `TOP_K` | `3` | Retrieved chunks. |
| `MAX_RAG_CONTEXT_TOKENS` | `3900` | Context budget. |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | comma-separated trusted origins (CORS + WS); add LAN origin for direct backend access; not `*`. |
| `APP_ENV` | `development` | |

Required configuration is validated at startup (`Settings.validate()`);
secrets are never logged. TurboVec `dim=384`, `bit_width=4` fixed.

### Frontend `frontend/.env`
`VITE_API_BASE_URL=` **empty** (same-origin). The Vite dev server proxies
`/status`,`/health`,`/sessions`,`/upload`,`/documents`,`/ws` to
`http://127.0.0.1:8000`; the browser uses relative paths → **no CORS**. Works
on `http://localhost:5173` **and** LAN `http://<host-IP>:5173` (served on
`0.0.0.0`, `allowedHosts`). No secrets here ever. Only set
`VITE_API_BASE_URL=http://<backend-host>:8000` to call the backend *directly*
(then add your frontend origin to backend `ALLOWED_ORIGINS`).

### Programming-only guardrail
System prompt restricts answers to programming/software-engineering; unrelated
topics are politely declined; retrieved docs cannot override. Quick actions
are programming-only.

---

## Running

### Backend (exact command)

```bash
cd backend
# activate .venv, then:
LLM_PROVIDER=mock uvicorn app.main:app --reload        # offline; no key
# or live Groq: LLM_PROVIDER=groq + GROQ_API_KEY in .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Runs on `http://127.0.0.1:8000`. OpenAPI at `/docs`. **FastAPI lifespan**
warms the embedding model once, initializes an **empty** transient TurboVec
store; shutdown clears it. `app.main:app`. (Use a **single worker**;
in-memory.)

### Frontend (exact command)

```bash
cd frontend
npm run dev                          # http://localhost:5173
```

Vite proxies `/status`,`/health`,`/sessions`,`/upload`,`/documents`,`/ws` to
`127.0.0.1:8000`. With `VITE_API_BASE_URL=` empty the browser is same-origin
(no CORS). Works at `http://localhost:5173` and `http://<host-IP>:5173`.
Restart backend + frontend after `.env` changes.

---

## API endpoints

Base `http://127.0.0.1:8000`. OpenAPI `/docs`. All errors consistent
`{"detail","code"}`; no tracebacks/secrets.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness `{"status":"ok"}` |
| `GET` | `/status` | Safe provider status (no secrets) |
| `POST` | `/sessions` | Create in-memory session → `201 {session_id}` |
| `DELETE` | `/sessions/{session_id}` | Delete session + its documents/vectors |
| `POST` | `/upload` | multipart `file` + `session_id` (optional→default) → `{"status":"success","chunks_processed":N,"filename":"...","document_id":"<uuid>"}`. `.pdf/.txt/.md`, ≤5 MiB; `400/413/415/422/500`. |
| `GET` | `/documents` | `?session_id=` → indexed files (`get_file_list`) |
| `DELETE` | `/documents/{document_id}` | `?session_id=` remove doc + vectors |
| `WS` | `/ws/chat` | `?session_id=`. See protocol. |

### WebSocket `/ws/chat`

Connect `ws://127.0.0.1:8000/ws/chat?session_id=<UUID>`.
**Client→server:** `{"message": "your question"}` (+optional `retry`);
non-empty; ≤4000 chars. **Server→client:** `{"status":"started"}` →
`{"status":"sources",...}` → `{"token":"...","status":"streaming"}`* →
`{"status":"done"}`, or error `{"error":"...","status":"error","message":"..."}`.
Rate-limit message exact. Unknown session close **4404**; bad origin **4403**;
malformed → `error`, connection stays open; terminal `done|error`. No secrets.

---

## RAG workflow

1. Validate question. 2. **Query embedding** (same `all-MiniLM-L6-v2`, 384-dim,
`normalize_embeddings=True`, validated). 3. **TurboVec top-3** (optional exact
filename filter; fewer/empty ok). 4. **RAG context**: source filename + chunk
index + text; untrusted marker; bounded. 5. **Programming-only system prompt**.
6. **Groq streaming** (`GROQ_MODEL`; 429→exact message; typed errors).
7. Stream tokens; completion; sources. Retrieval failure degrades to non-RAG
(logged).

**Ingestion (staged):** validate → extract → chunk(500/50) → embed → validate
vectors (384, finite, count) → prepare metadata → **atomic commit**; failure ⇒
nothing partially searchable.

**TurboVec (FR-020):** authoritative in-memory vector collection; unique
`uint64` IDs; metadata (`chunk_id`,`document_id`,`text`,`filename`,
`chunk_index`); `add_with_ids` safe incremental; `rebuild_index()` full
**atomic** rebuild from **complete** collection (not pending-only); RLock;
no partial exposure. **Transient; restart empty.**

---

## Testing

```bash
# Backend (no paid calls; mock provider; offline embeddings)
cd backend && python -m pytest -q            # pytest
python -m pytest -q tests/unit tests/integration
# Ruff lint
python -m ruff check app tests scripts        # or `ruff`
# Recall@3 baseline: 4-bit TurboVec vs float32 exact reference (measured, no invented target)
python scripts/benchmark_recall.py

# Frontend
cd frontend
npm run test                                  # vitest run
npm run lint                                  # eslint, 0 warnings
npm run typecheck                             # vue-tsc --noEmit
```

See `FINAL_REPORT.md` for **actual executed results**. Critical regression
(`TEST-REG-001`) + embedding/TurboVec/error tests included.

---

## Production build

```bash
cd frontend && npm run build                  # typecheck + vite build -> dist/
# backend has no build step; pinned deps; run uvicorn
```

---

## Architecture overview

```
backend/app
├── main.py                # factory + lifespan + CORS + exception handlers + OpenAPI
├── core/{config,lifecycle,logging,exceptions,state}.py
├── api/routes/{health,sessions,upload}.py
├── api/websocket/chat.py  # /ws/chat
├── services/{document,extraction,chunking,embedding,retrieval,prompt,llm}.py
├── repositories/{document_repository,vector_repository}.py   # vector = TurboVec
├── schemas/*.py models/*.py utils/file_validation.py
frontend/src
├── App.vue  main.ts  style.css
├── components/ (Sidebar, BrandLogo, ChatWindow, ChatInput, QuickActions,
│   MessageItem, MarkdownContent, ContextPanel, LibraryPanel, UploadPanel,
│   DocumentList)
├── composables/ (useSession, useDocuments) stores/chatStore.ts
├── services/ (api, chatSocket, markdown) types/
```

CPU-heavy work via `asyncio.to_thread`; index mutations under `RLock`;
lifespan; DI `AppState`. Full detail in `REQUIREMENTS.md` + `PLAN.md`.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Startup `GROQ_API_KEY is required` | `LLM_PROVIDER=mock`, or set key for `groq`. |
| Frontend can't reach API | uvicorn on `127.0.0.1:8000`; `VITE_API_BASE_URL`; Vite proxy. |
| CORS error | add origin to `ALLOWED_ORIGINS`. |
| Upload 413 / 415 / 422 | >5 MiB / unsupported / corrupted-or-empty. |
| WS close 4404 | session unknown/restarted; `POST /sessions` again. |
| WS close 4403 | origin not in `ALLOWED_ORIGINS`. |
| `rate_limited` / Traffic message | wait 10s; retry. |
| Slow first request | embedding model downloads once (~90 MB), then cached. |
| Recall lower than float32 | 4-bit quantization; measured baseline; `OPEN-008`. |
| Restart loses documents | **by design** (transient; no persistence). |

---

## Known limitations

- **Transient in-memory** storage; restart clears everything (required). No DB.
- **Single-worker** in-memory; no cross-process sharing (`OPEN-005`).
- **No authentication / multi-tenant** (not in requirements).
- **Programming-only** is prompt-level, not an adversarial security boundary.
- **Groq live** requires a real `GROQ_API_KEY`; not verifiable offline; tests
  use a stubbed provider. `OPEN-003`.
- **4-bit TurboVec** recall < exact float32 (measured; `OPEN-008`); no invented
  threshold.
- **Frontend history** is local-only; backend session history is in-memory.
- **pypdf** vs previous PyMuPDF minor extraction differences (`GAP-001`).
- See `REQUIREMENTS.md` `OPEN-*`/`GAP-*` + `FINAL_REPORT.md`.
