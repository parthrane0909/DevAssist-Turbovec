# DevAssist Chatbot — Implementation Plan

**Status legend:** `[ ]` todo · `[x]` done · `[~]` in progress · `[!]` blocked.
Updated after every increment with completed work, changed files, decisions,
and test results. **No test is recorded as passed unless it was executed.**

---

## Phase 0 — Inspection (done)

- `[x]` Inspected working directory. It is a **git repo** (branch `master`, **no
  commits**, no history to preserve), **not empty**: existing partial
  DevAssist implementation (backend FastAPI + frontend Vue3). Nothing
  destructive performed; no existing work overwritten.
- `[x]` Existing structure: `backend/app/{main,core,api,services,repositories,
  schemas,models,utils}`; `backend/tests/{unit,integration}`;
  `backend/.venv` (Python 3.12.3); `backend/requirements.txt`;
  `backend/.env` (git-ignored; **not read/printed**); `backend/.env.example`;
  `frontend` Vue3+TS+Vite+Tailwind4+Pinia; `frontend/node_modules`;
  `frontend/package-lock.json`; `frontend/dist`; README references (missing)
  `REQUIREMENTS.md`/`PLAN.md`.
- `[x]` **Reusable:** FastAPI app factory + lifecycle-ready `AppState`, typed
  `Settings`, exceptions, logging w/ secret redaction, extraction, chunking
  (500/50), embedding (all-MiniLM-L6-v2, cached, normalized), retrieval,
  programming-only prompt builder, Groq SDK service + mock, WS protocol,
  Pydantic schemas, sessions, document repo, Vue3/Pinia services, chat socket,
  markdown/code rendering, tests.
- `[x]` **Conflict identified:** repo uses **FAISS** (`faiss-cpu`); task
  mandates **TurboVec**. → swap engine, keep contracts. (`GAP-*`, `FR-015`.)
- `[x]` **Conflict identified:** repo uses **PyMuPDF**; task mandates
  **pypdf** for PDF extraction. → switch extraction, preserve behavior.
  (`GAP-001`.)
- `[x]` **Conflict identified:** repo's frontend is purple 4-panel; task
  mandates dark futuristic monochromatic redesign. → rebuild UI on same
  services/store. (`GAP-006`.)
- `[x]` **Conflict identified:** upgrade-guide **rebuild defect** (rebuild
  from only pending embeddings). → full authoritative rebuild / atomic swap.
  (`GAP-008`, `FR-020`.)
- `[x]` **Contract reconciliation:** original session-less contract vs repo
  sessions. → WS `session_id` **required** (executed test); upload `session_id` **optional**→default; retain sessions API. (`GAP-005`.)
- `[x]` **Error shape:** emit `{"error"}` + `{"status":"error","message"}`.
  (`GAP-004`.)
- `[x]` Runtimes verified: Python 3.12.3; Node v20.20.2; npm 10.8.2.
- `[x]` Baseline tests executed: backend **232 passed**; frontend **75 passed**.
- `[x]` TurboVec verified on PyPI **1.1.2**; API probed
  (`IdMapIndex(dim=384,bit_width=4)`, `add_with_ids`, `search(q2d,k[,allowlist])`
  → `(scores,uint64 ids)`, `contains`, `remove`, k>n→n results, 4-bit self
  score ≈0.997 not 1.0). **No real Groq key read/printed.**
- `[x]` Embedding model `all-MiniLM-L6-v2` cached locally; offline-capable.

## Phase 1 — Requirements documentation (done before implementation)

- `[x]` `REQUIREMENTS.md` (all 16 sections; FR/NFR/GAP ids; DOCUMENTED vs
  RECOMMENDED FILL vs ASSUMPTION vs OPEN QUESTION).
- `[x]` `PLAN.md` (this file).
- **Gate:** no implementation until both exist. ✅

---

## 1. Architecture implementation plan

### Backend (FastAPI async, Python 3.12)

```
backend/app
├── main.py                 # factory + lifespan + CORS + exception handlers + OpenAPI
├── core/config.py          # pydantic-settings; no secrets in code; validate()
├── core/lifecycle.py       # lifespan: init embedding + TurboVec + resources; warm model
├── core/logging.py         # secret-redaction filter
├── core/exceptions.py      # typed errors + RATE_LIMIT_MESSAGE
├── core/state.py           # AppState DI container
├── api/routes/{health,sessions,upload}.py
├── api/websocket/chat.py   # /ws/chat
├── services/{document,extraction,chunking,embedding,retrieval,prompt,llm(=groq)}.py
├── repositories/{document_repository,vector_repository}.py   # vector = TurboVec
├── schemas/*.py            # Pydantic
└── models/*.py             # dataclasses
```

- **TurboVec store** replaces FAISS inside `VectorRepository`. `from turbovec
  import IdMapIndex`. `dim=384`, `bit_width=4`. Per-session index + global
  default session. **Authoritative in-memory `_entries[session][vector_id] =
  (vector, VectorRecord)`**; `_next_id` monotonic `uint64`. `threading.RLock`.
- **Search** builds 2-D float32 query; `k=min(top_k, n)`; `k==0→[]`; optional
  **filename** filter via TurboVec `allowlist` (exact match; empty→[]);
  dimension validated; NaN/inf rejected; returns `(record, score)`; preserves
  metadata; **never observes partial state** (reads under lock; snapshot).
- **Mutation** staged + atomic (`FR-007/20`): `add_with_ids` under lock;
  `remove_document` filters authoritative set + **atomic full rebuild**;
  `clear`; `rebuild_index` builds **fresh** index from **complete** collection
  in local var, **atomically swaps**; on any failure, restore from authoritative
  and rebuild; never partial. `clear_session`, `get_file_list`.
- **CPU offload:** `asyncio.to_thread` for extract/embed/vector ops; bounded
  by default executor; lock protects mutations. Embedding model loaded **once**
  in lifespan + module cache; `warmup()`.
- **Lifespan:** initialize embedding + TurboVec + app resources; shared
  `AppState`; settings `validate()`; fail fast.
- **Reliability:** staged ingestion; no partial docs on failure.
- **No FAISS, no persistence.**

### Embedding service

`sentence-transformers/all-MiniLM-L6-v2`; `normalize_embeddings=True`;
float32; `(n,384)`; count match; **reject NaN/inf**; typed `EmbeddingError`;
same model for docs+queries; cached once. (Add NaN/inf + dim==384 checks.)

### Extraction service

Separate; `.pdf`→**pypdf**; `.txt/.md`→UTF-8; empty→error; corrupt→typed;
cap; no disk. **(PyMuPDF→pypdf `GAP-001`.)**

### Chunking service

`chunk_text(text, 500, 50)`; step 450; reusable; testable. **Unchanged.**

### RAG + Groq

`RetrievalService` (top-3, optional filename); `prompt_service` (programming-
only + untrusted context + budget); `GroqLLMService` (async Groq, streaming,
429→exact message, bounded retry, typed errors, secret-free logs);
`MockLLMService` (tests/dev). Provider abstraction `LLMService`.

### WebSocket `/ws/chat`

`ChatMessageIn` validation; ordered events; disconnect/cancel; typed errors;
no secrets; terminal `done|error`. session optional.

### Contracts (preserve + additive)

`POST /upload` (+`session_id` optional→default); `WS /ws/chat`; retained
`/sessions`, `DELETE /documents`, `/health`, `/status`; additive `GET
/documents`. WS session required; upload session optional→default; shapes kept. `FR-045/46/47`, `GAP-005`.

### Frontend (Vue3 + TS + Vite + Tailwind4 + Pinia)

Rebuild UI on **same** `services/{api,chatSocket,markdown}`, `stores/chatStore`,
types, backend contracts. **Dark futuristic monochromatic glassmorphism**;
sidebar; welcome; composer; quick actions; chat markdown+code+streaming;
knowledge; history (frontend-only); responsive; reduced-motion; a11y; no fake
controls. Keep backend logic intact.

---

## 2. Backend implementation phases

- **B1 Foundation:** preserve app factory; typed settings; **add lifespan**;
  logging; exceptions; routing; schemas. *(B1 largely exists; add lifespan.)*
- **B2 Ingestion:** validation; **pypdf** extraction; chunking 500/50; embed
  384 validated; **tests**. *(Mostly exists; swap PDF lib; add NaN/inf/dim.)*
- **B3 TurboVec:** rewrite `VectorRepository` → TurboVec; IDs; metadata;
  search + filename filter; clear; `get_file_list`; **safe rebuild**;
  concurrency; **tests incl. TEST-REG-001**. Remove `faiss-cpu`. *(Core.)*
- **B4 RAG+Groq:** retrieval; prompt; Groq streaming; 429 message; WS; mock;
  error mapping. *(Mostly exists; verify.)*
- **B5 QA/docs:** full test run; lint; typecheck; build; **recall benchmark**;
  README; FINAL_REPORT.

---

## 3. Frontend implementation phases

- **F1 Foundation:** Vue3+TS+Vite+Tailwind4+Pinia (exists); rebuild shell.
- **F2 Design system:** CSS tokens; atmosphere; logo; transitions;
  reduced-motion; no fake controls.
- **F3 Components:** Sidebar; Welcome; Composer; QuickActions; Chat; Message
  (md/code/copy/stream); Knowledge; History; responsive.
- **F4 Integration:** api; chatSocket (+`error` key); upload; sources; status;
  error handling; store.
- **F5 QA:** Vitest; lint; typecheck; build.

---

## 4. Storage decisions

- **Vector store:** in-memory TurboVec `IdMapIndex`, dim 384, 4-bit, per
  session + default; transient; restart empty. No DB; no disk. **No FAISS.**
- **Document/chunk metadata:** in-memory repos; no DB. Authoritative vector
  copy in-memory for rebuild. **No persistence.**
- **Chat history:** backend in-memory per session; **frontend-only** persistent
  history (localStorage) optional + clearable; no persistent conversation DB.
- **Uploads:** in-memory bytes only; never written to disk; no restoration.
- `.env` secrets git-ignored.

---

## 5. Integration dependencies

- **TurboVec `1.1.2`** (verified; pinned) — replaces faiss-cpu.
- **sentence-transformers `all-MiniLM-L6-v2`** (local; cached; offline).
- **Groq Cloud API** + `groq` SDK — `GROQ_API_KEY` env; `GROQ_MODEL`; streaming;
  429. **Cannot verify live streaming without a real key**; integration
  implemented; mock tests offline. `OPEN-003`. (If key present, smoke test;
  report honestly.)
- **pypdf** for PDF. FastAPI/Uvicorn/Pydantic v2/python-multipart/NumPy.
- Vue3/Vite/Tailwind4/Pinia/markdown-it/highlight.js/DOMPurify; Node 20.

---

## 6. Testing strategy

- **Backend pytest** unit + integration; mock provider; **no paid calls**.
  Mandatory list + **TEST-REG-001** + integration list (REQUIREMENTS §18).
  Concurrency/atomicity; restart-clears; partial-upload; error paths; rate-limit.
- **Recall benchmark** (script, not unit assert): 4-bit TurboVec vs float32
  reference; recall@3, top-3 overlap, ranking, latency, memory; **document
  measured baseline; no invented target** (`OPEN-008`).
- **Frontend Vitest** + @vue/test-utils + jsdom; retain + adapt to redesign.
- **Gates:** pytest; vitest; ruff; `vue-tsc`/tsc; production `vite build`;
  app startup; Vue→FastAPI upload + WS streaming; document ingestion;
  multiple-doc; transient; error handling. **Honest reporting.**

---

## 7. Documentation strategy

`REQUIREMENTS.md` (source of truth), `PLAN.md` (progress + **decision log**),
`README.md`, `.env.example`, OpenAPI `/docs`, this `FINAL_REPORT.md`. Synced
with actual implementation; nothing unimplemented documented.

---

## 8. Implementation checklist

### Phase 1
- [x] Inspect; preserve; identify reuse/conflicts; runtimes; baseline tests.
- [x] `REQUIREMENTS.md`. - [x] `PLAN.md`.

### Phase 2 backend
- [x] **B3 TurboVec swap** (no FAISS; dim384/4-bit; metadata; search+filename; clear; get_file_list; safe atomic full rebuild; safe incremental; RLock; asyncio.to_thread; staged atomic commit + rollback; 251 backend tests incl. TEST-REG-001 + TurboVec tests; **live Groq smoke passed**)
  *remaining sub-items in checklist below* (no FAISS); IDs; metadata; search+filename;
      clear; get_file_list; safe atomic rebuild; concurrency; tests + REG-001.
- [x] **pypdf** extraction; tests (pymupdf construction replaced).
- [x] **Embedding** NaN/inf/dim==384 validation.
- [x] **Lifespan** init + eager embedding warm; shared state.
- [x] `GET /documents`; upload session optional→default; WS session required; see D-05.
- [x] WS `error` key + `message`; preserve shapes; no secrets.
- [x] requirements pinned; `.env.example` (turbovec; no faiss); reproducible.

### Phase 3 frontend
- [x] dark futuristic redesign per REQUIREMENTS §12 (tokens, atmosphere, logo,
      sidebar, welcome, composer, quick actions, chat md/code, knowledge,
      history, responsive, a11y, reduced-motion, no fake controls).
- [x] keep services/store contracts; add `error` read; rebuild on same API.

### Phase 4 integration
- [x] Vue→FastAPI upload→…→TurboVec; Vue→WS→embed→TurboVec→RAG→Groq→stream→Vue.
- [x] real checks (production no mocks; mock only LLM_PROVIDER=mock); error handling; **live Groq smoke passed**.

### Phase 5 QA (must actually run)
- [x] backend pytest (252). - [x] frontend vitest (81). - [x] ruff. - [x] typecheck.
- [x] production build. - [x] startup. - [x] comm. - [x] ingestion. - [x]
      multi-doc. - [x] WS stream. - [x] transient. - [x] errors. - [x] recall.
- [x] security review; no secrets; .gitignore.

### Phase 6 cleanup + docs
- [x] remove dead code/unused; no hardcoded secrets; sync docs; FINAL_REPORT.

---

## 9. Known risks

- **TurboVec 4-bit recall vs FAISS float32:** measure; no threshold; `GAP-007`.
- **TurboVec version drift / API:** pinned 1.1.2; tested; `OPEN-006`.
- **No live Groq key available here:** implement + offline tests; honest;
  `OPEN-003`,`FR-030`. Rate-limit path tested via mock; exact message.
- **Rebuild defect (upgrade guide):** explicitly avoided; regression-tested.
- **PyMuPDF→pypdf:** minor extraction differences; `GAP-001`.
- **Concurrency:** RLock + atomic swap + `asyncio.to_thread`; stress tested.
- **Frontend redesign breadth:** reuse services; retest; keep contracts.
- **Original TurboVec Upgrade Guide not in repo:** `GAP-010`; requirements
  reconstructed; open questions surfaced.
- **Single-worker in-memory:** `OPEN-005`; no persistence (by requirement).

---

## 10. Completion criteria

Mirrors REQUIREMENTS §13 acceptance + §18 quality. Complete only when:
all mandatory FR satisfied; TurboVec `IdMapIndex` dim384/4-bit; no FAISS; 500/50;
384; `all-MiniLM-L6-v2`; `normalize_embeddings=True`; top-3; filename filter;
5 MiB; WS `/ws/chat` shapes; `POST /upload` shape; **safe full rebuild**;
**TEST-REG-001 passes**; transient; restart-clears; programming-only;
429 exact message; Groq streaming; modular/typed/DRY; **backend tests, frontend
tests, lint, typecheck, production build, startup, integration, ingestion,
multi-doc, WS, transient, error handling all executed & green**; docs synced;
`FINAL_REPORT.md`. **No false completion claims.** External-service
verification limits (e.g. live Groq without credentials) reported honestly.

---

## 11. Implementation decision log

(Append on each increment. Most recent last.)

| # | Decision | Rationale / impact | Files |
|---|---|---|---|
| D-01 | Keep FastAPI + Vue3/Pinia + retain contracts | task: upgrade FAISS→TurboVec only; preserve existing | all |
| D-02 | **Replace FAISS with TurboVec `IdMapIndex(dim=384,bit_width=4)`**; pinned **1.1.2** (verified API) | FR-015/16, no FAISS | `requirements.txt`, `vector_repository.py` |
| D-03 | **Authoritative in-memory vector collection + atomic full rebuild**; safe incremental `add_with_ids`; RLock; asyncio.to_thread | FR-020/41 (fix upgrade-guide rebuild defect); GAP-008 | `vector_repository.py`, `vector_service.py` |
| D-04 | `uint64` monotonic vector IDs ↔ metadata; chunk/doc UUIDs; no reuse | FR-019/24, NFR-009 | `models/chunk.py`, `vector_repository.py` |
| D-05 | WS `session_id` required (executed test); `POST /upload` `session_id` optional + default in-memory session (original contract; additive; no test breaks); keep sessions API; GAP-005 surfaced | preserve existing + original; FR-038; GAP-005 | `api/*`, `session_service.py` |
| D-06 | **pypdf** for PDF (mandated); behavior preserved; test-PDF construction moved off PyMuPDF; PyMuPDF removed | GAP-001; FR-005; stack | `extraction_service.py`, `requirements.txt`, tests |
| D-07 | **GAP-004** error event emits `{"error"}` + `{"status":"error","message"}` | spec + retained | `schemas/websocket.py`, frontend socket |
| D-08 | Keep `mock` provider; `LLM_PROVIDER=groq|mock`; live Groq no fallback; **GROQ_MODEL default `llama-3.3-70b-versatile` preserved**; `OPEN-003` | FR-030/32, GAP-002/003 | `llm_service.py`, `config.py` |
| D-09 | **Lifespan** init + eager embedding warm + shared AppState; keep `create_app(settings,llm_service)` injection for tests | FR-042/14/17 | `main.py`, `core/lifecycle.py`, `core/state.py` |
| D-10 | Embedding validation adds **dim==384 + NaN/inf + dtype + count** | FR-013 | `embedding_service.py` |
| D-11 | Additive **`GET /documents`** (get_file_list) | FR-047/23 | `api/routes/upload.py`, `vector_repository.py` |
| D-12 | **RATE_LIMIT_MESSAGE exact**; bounded retry retained; no silent change | FR-031, NFR-012 | `core/exceptions.py`, `llm_service.py` |
| D-13 | **Frontend rebuild** dark futuristic monochromatic glassmorphism on same services/store; no backend change; no fake controls | GAP-006, REQUIREMENTS §12 | `frontend/src/**` |
| D-14 | **4-bit recall** measured vs float32; documented; no invented threshold | `OPEN-008`, `GAP-007` | benchmark script + docs |
| D-15 | `.env.example` `VECTOR_STORE=turbovec`; remove `faiss-cpu`; pinned deps; no secrets | NFR-001/13/20 | `backend/.env.example`, `requirements.txt`, `.gitignore` |

### Baseline (executed)
- backend `pytest`: **232 passed** (pre-change, FAISS).
- frontend `vitest`: **75 passed** (pre-change).

### Increment log
(See "Progress tracking" appended per iteration below.)


## 12. Progress tracking (append-only)

### Iteration 1 — foundation (done)
- **Completed:** inspection; `REQUIREMENTS.md`; `PLAN.md`; reuse map;
  conflict resolution; runtimes; baseline tests (BE 232 / FE 75 executed).
- **Changed files:** `REQUIREMENTS.md`, `PLAN.md`.
- **Decisions:** D-01..D-15. **Tests:** baseline executed green.

### Iteration 2-4 — backend: TurboVec + ingestion + lifespan (done)
- **Completed:** B3 TurboVec swap; pypdf; embedding validation; lifespan;
  staged atomic commit + rollback; error event `error` key; `GET /documents`;
  pinned requirements; `.env.example`; session contract reconciliation.
- **Changed files:** `backend/app/repositories/vector_repository.py`,
  `app/repositories/...`, `app/services/vector_service.py`,
  `app/services/document_service.py`, `app/services/embedding_service.py`,
  `app/services/extraction_service.py`, `app/services/retrieval_service.py`,
  `app/services/session_service.py`, `app/models/chunk.py`,
  `app/core/lifecycle.py`, `app/core/config.py`, `app/main.py`,
  `app/api/routes/upload.py`, `app/api/websocket/chat.py`,
  `app/schemas/websocket.py`, `backend/requirements.txt`,
  `backend/.env.example`, `backend/pyproject.toml`, `backend/scripts/*`,
  `backend/tests/**`, removed `faiss-cpu` + `pymupdf`.
- **Decisions:** D-02..D-12. **Tests:** `pytest` **252 passed** (executed);
  ruff clean; **live Groq smoke passed** (real streamed `done`; programming
  + programming-only refusal); **restart clears store** (executed);
  recall baseline measured (below).

### Iteration 6-7 — frontend redesign + integration (done)
- **Completed:** dark futuristic monochromatic glassmorphism redesign on same
  services/store; `BrandLogo`, `QuickActions`, `WelcomeScreen`; restyled
  `Sidebar/ChatWindow/ChatInput/MessageItem/ContextPanel/LibraryPanel/
  UploadPanel/DocumentList`; `App.vue` atmosphere; `error` key; a11y; reduced
  motion; responsive; no fake controls. Core unchanged.
- **Changed files:** `frontend/src/**`, `frontend/tests/welcomeScreen.spec.ts`.
- **Tests:** vitest **81 passed**; eslint clean; `vue-tsc` clean; `vite build`
  OK (executed). Dev server + production build startup verified.
- **Decisions:** D-13.

### Iteration 8 — recall baseline (done, measured)
- `backend/scripts/benchmark_recall.py` executed:
  config dim=384 bit_width=4 N=1000 Q=200 k=3 seed=42;
  build≈123 ms; ref float32 top-3≈9.6 ms(all Q); TurboVec query mean≈37.9 µs
  p50≈36.9 µs p95≈40.7 µs; **recall@3=0.8350**; **top-3 overlap(Jaccard)=
  0.7605**; **top-1=0.8550**; exact-ranking=0.3800; peak mem(build)≈43.6 KiB.
  Random normalized 384-d data is worst-case; no invented target (`OPEN-008`).
- **Decision:** D-14.

### Iteration 9-10 — QA + docs (done)
- Backend pytest 251; ruff; FE vitest 81; eslint; vue-tsc; build; startup;
  WS end-to-end; upload; multi-doc; transient; errors; **live Groq**;
  no-secret scan; no-FAISS scan. `README.md`, `REQUIREMENTS.md`, `PLAN.md`,
  `FINAL_REPORT.md`, `.env.example`, `.gitignore`.

### Connectivity fix — frontend↔backend CORS / Vite proxy (this task)

- **Root cause:** `frontend/.env` set `VITE_API_BASE_URL=http://localhost:8000`,
  so `api.ts` made **cross-origin** requests directly to `localhost:8000`,
  bypassing the already-present Vite proxy. Browser origin
  `http://192.168.1.16:5173` is not in backend `ALLOWED_ORIGINS`, so CORS
  blocked `/status`, `/sessions`, etc. (not a TurboVec/RAG/Groq issue).
- **Solution (no backend logic / no TurboVec / no embedding / no RAG / no
  Groq / no ingestion changes):**
  1. `frontend/.env` + `.env.example`: `VITE_API_BASE_URL=` **empty**
     (same-origin relative paths).
  2. `frontend/src/services/api.ts`: robust `API_BASE` (trim, `?? ''`,
     no `/api` prefix); `websocketUrl` same-origin `ws(s)://host/ws/chat`
     (+`session_id`); additive `listDocuments`; existing paths/contracts
     preserved. (`GET /status`,`/health`,`POST /sessions`,`DELETE
     /sessions/{id}`,`POST /upload`,`GET /documents`,`DELETE
     /documents/{id}`,`/ws/chat`.)
  3. `frontend/vite.config.ts`: `server.host=0.0.0.0`; `allowedHosts`
     (localhost/127.0.0.1/.localhost/.trycloudflare.com + IPs always allowed;
     no hardcoded single LAN IP); **same-origin proxy** `/status`,`/health`,
     `/sessions`,`/upload`,`/documents`→`http://127.0.0.1:8000`
     `changeOrigin`; **`/ws`→`ws://127.0.0.1:8000` `ws:true`
     `changeOrigin`** upgrade + trusted-origin header; **no `/api` prefix**;
     endpoints preserved.
  4. `backend/app/core/config.py`: `allowed_origins` default expanded to
     `http://localhost:5173,http://127.0.0.1:5173`; **`is_origin_allowed` +
     CORS preserved**; `allow_credentials=true`; **NOT `*`**; LAN via
     configurable `ALLOWED_ORIGINS`; existing trycloudflare restriction kept.
     `backend/.env.example` documents comma-separated trusted origins + LAN.
- **Verified (executed):** restarted backend+frontend; **`http://localhost:
  5173` AND `http://192.168.1.16:5173`** page 200; proxied `/status` 200 on
  both; `POST /sessions` 201; upload via proxy 200; `GET /documents` 200;
  **WS through Vite proxy `ws://127.0.0.1:5173/ws/chat` with LAN Origin →
  `started→sources→streaming→done` +tokens**; session association; completion;
  (error/disconnection covered by backend tests + frontend socket tests);
  **no CORS errors** (same-origin); **no `/api/api`**; backend CORS security
  not weakened. **No TurboVec/embedding/RAG/Groq/ingestion changes.**
- **Tests added:** backend `tests/unit/test_cors.py` (8);
  frontend `tests/connectivity.spec.ts` (7); existing WS-origin + WS tests
  retained. **Results:** backend `pytest` **260 passed**; frontend `vitest`
  **88 passed**; `ruff` clean; `eslint` clean; `vue-tsc` clean; `vite build`
  OK. (Also `@types/node` devDependency added for Node-side config test.)
- **Docs:** `README.md` startup + proxy + `ALLOWED_ORIGINS`; this `PLAN.md`.

## Frontend Redesign (this task) — premium futuristic AI assistant

**Phase 1 inspection:** existing Vue3+TS+Vite+Tailwind4+Pinia; `.atmosphere`
CSS; `BrandLogo`; sidebar/welcome/composer/quick-actions/chat/knowledge/
history; sanitized markdown+highlight; api + Vite proxy + WS (unchanged);
tests. **Asset check:** no background image in repo; user provided
`frontend/public/assets/Pasted image.png` (2048×864 PNG, monochrome
particle-wave). **No silent substitution.** Derived exact copy
`frontend/public/assets/particle-wave-background.webp` via ImageMagick
(original kept); referenced `/assets/particle-wave-background.webp`.

**Functional preservation (STOP):** no backend change; no API/WS/session/
contract change; TurboVec/RAG/embedding/Groq/ingestion/chunk/top-3/transient
untouched; real data only; no fake controls; secure markdown; mock+groq.

### Visual design direction
Dark futuristic, minimal, premium, cinematic, monochromatic glass. Inspired
by Dribbble 27228034 / 27392554 + provided particle-wave. No generic
dashboard/template. Rounded organic shapes; not all rectangles; not all cards.

### Colour palette
`#050505` bg · `#09090B` secondary · `#0A0A0D` sidebar · glass
`rgba(255,255,255,.035)` / elevated `.065` · text `#F5F5F5`/`#A1A1AA`/`#71717A`
· border `.10` / hover `.24` · ambient `.12` · semantic status only. No
dominant blue/purple/pink/multicolour. Centralized tokens.

### Typography
Clean sans; semibold; tight tracking; responsive ~26→30px heading; readable
measure; mono code; typeset markdown. 

### Component hierarchy
`AnimatedParticleBackground` (global) → app shell → `Sidebar` → `BrandLogo`
→ `ChatWindow`(header + `WelcomeScreen`|chat + `ChatInput` + `QuickActions`
+ `MessageItem`/`MarkdownContent` + sources) → `ContextPanel`/`LibraryPanel`
(`UploadPanel`/`DocumentList`). Reusable; no giant components; no dup logic.

### Logo
Original minimalist geometric SVG `BrandLogo` (connected angular), monochrome
white/silver, icon + horizontal, sizes, subtle breathing glow; no third-party
trademark. Favicon SVG. Consistent. **DevAssist** name kept.

### Background implementation — `AnimatedParticleBackground.vue`
3 layers, exact provided image, no distortion, no pointer events, behind all.
- **L1 primary**: `/assets/particle-wave-background.webp` cover; slow
  translateX + subtle translateY + scale 1→1.07; **35–50s**.
- **L2 depth/parallax**: same image offset, lower opacity `.12–.25`, diff
  duration **45–65s** + reverse direction; no visible edges (oversize +
  padded keyframes; never negative inset exposure).
- **L3 ambient**: CSS radial silver-white glow, slow **18–30s**.
Overlays keep center readable. `transform`/`opacity` only; no canvas/JS loops;
no extra deps; `will-change` minimal. **`prefers-reduced-motion`**: stop,
static image. Responsive (`background-position`, `background-size`, no
overflow). 

### Animation system — `motion.css`
Reusable `@keyframes` + classes; `--ease`, `--dur-*`; staggered reveals;
button hover/active/focus/loading/success; sidebar; logo breathing; streaming
cursor; popover; reduced-motion. CSS-first; perf; no aggressive spinning.

### Layout changes
header polish; large composer (**min 150px; max-w ~880px; rounded-2xl; pad**);
welcome centered; rounded/glass; responsive.

### Responsive
desktop full sidebar + centered; tablet collapsible + adjusted; mobile compact
nav + full-width composer + stacked + no horizontal overflow + readable code.

### Accessibility
semantic; keyboard; focus-visible; labels; contrast; touch targets; aria;
**reduced-motion**.

### Files created
`AnimatedParticleBackground.vue`, `motion.css`, `public/assets/
particle-wave-background.webp`, `public/favicon.svg`. **Modified:**
`style.css`,`App.vue`,`BrandLogo.vue`,`index.html`,`ChatWindow`,`ChatInput`,
`Sidebar`,`QuickActions`,`MessageItem`,`UploadPanel`,`ContextPanel`,
`LibraryPanel`,`DocumentList`,`style`. 

### Testing
existing vitest retained + additions; `npm run test/lint/typecheck/build`;
backend `pytest` untouched; live integration re-verified. **No false claims.**

### Status
See `FRONTEND_REDESIGN_REPORT.md`.

## Frontend Visual Refinement (this task) — real animated particles + Josefin Sans + typography + buttons + focus

**Backend untouched.** Frontend-only. No API/WS/RAG/TurboVec/Groq/ingestion
change. No new animation library. No replacing supplied asset. No destructive
git. **`FRONTEND_MOTION_PLAN.md`** created (full plan + checklist). See
`FRONTEND_REDESIGN_REPORT.md`.

### Inspection (why prior looked static/small)
Prior bg = CSS-only 3-layer on one image → imperceptible motion; buttons 1px
lift + `.97` too subtle; Inter/system + small type; **composer `focus-within`
bright border + ring + shadow**; small sizing. Detail in motion plan.

### Background — real animated particle system
`AnimatedParticleBackground.vue` **rewritten**: keeps EXACT
`/assets/particle-wave-background.webp` (original kept; **no substitution**)
as subtle underlay + **transparent Canvas 2D + `requestAnimationFrame`**.
- structured grid ~3.5k–6k (`src/animation/particleWave.ts`; `GRID_COLS
  100–140`,`GRID_ROWS 35–55`, adaptive `adaptiveGrid`, `MIN/MAX_PARTICLES`);
  silver/white; depth opacity; radius `0.7–1.8`.
- **multi-sine wave** `waveDisplacement` (given baseline; tuned); continuous;
  no reset; **3D `project` perspective**; peaks/valleys; depth scale; **thin
  connecting lines**; sparse floating lights; thin flowing contours; subtle
  silver radial light; readability overlay; central darkness.
- continuous independent of mouse; **subtle smooth mouse parallax** + return;
  **capped FPS `MAX_FPS`**; **`DPR_CAP`**; **resize + ResizeObserver**;
  **no per-render new loop**; **no allocation in loop** (reused `Float32Array`
  + floating array); **lifecycle cleanup** (cancel rAF + remove listeners +
  disconnect + motion listener); **pause when `document.hidden`**;
  **`prefers-reduced-motion`** static single frame + disabled CSS; **Canvas
  fallback** image; `pointer-events:none`; `aria-hidden`.
- **Pure `particleWave.ts`** → movement verified by unit tests **without**
  image input.
**Old CSS 3-layer + `@keyframes apb-*` removed.**

### Real verification (executed; no image-input needed)
**Chrome headless `google-chrome` CDP** (no new npm dep; not Playwright):
navigated app; `hasCanvas:true` 1440×757; `font:"Josefin Sans",sans-serif`;
h1 correct; `overflowX:false`; **two screenshots 2000ms apart →
`compare -metric AE` changed-pixel count 310085; `RMSE` 0.060`** →
**actual visible motion**; **`prefers-reduced-motion:reduce` → `AE=0`**
(static); **no console CORS error**; **not** merely screenshot. **Pixel-
perfect/readability not claimed** (this model can't read images).

### Typography — Josefin Sans
Google Fonts `Josefin+Sans:wght@300;400;500;600;700` + `display=swap`;
`--font-sans:'Josefin Sans',sans-serif`; **applied everywhere** (sidebar,
nav, header, welcome, composer, buttons, chat, assistant, code **labels**,
knowledge, upload, status, tooltips, dialogs); no leftover Inter/system;
`sans-serif` fallback; mono kept for code glyphs (not previous default).
**Scale-up**: welcome 36→42; supporting 17–19; sidebar brand ~20–22 nav
15–16; section 23–28; composer input 17–19 + placeholder; quick actions
14–15; user 16–18; assistant 16–18; code 14–15; status 12–14; line-height/
letter-spacing; responsive; not indiscriminate.

### Composer focus border removed
Inspected `ChatInput`,`style.css`,`motion.css`,focus utils. Removed
container `focus-within` border + `0_0_0_1px` ring + shadow + border-color
transition; **no sudden white border/outline/ring/glow**; seamless glass;
**keyboard accessible** subtle inner `.composer-input:focus-visible`
inset `1px rgba(255,255,255,.18)`, `outline:none`, not whole-box. No
unwanted focus border. 

### Button system (centralized `.da-btn` + `.da-press` + global `button`)
Shared variants `.da-btn--primary/--ghost/--icon/--pill`; default depth;
**hover lift + brighten + smooth bg + soft shadow + icon motion**; **active
scale-down + return**; `focus-visible` accessible (not aggressive); disabled
no movement + `aria-busy`; **180–240ms hover / 100–140ms press**; **not**
disabled; no giant ripple; premium. Per-action `.da-icon--rotate-plus/
--send/--clip/--copy/--retry/--chevron`, `.da-collapse-icon`. Applied:
**New Chat, nav, quick actions, send, attach, copy, retry, clear, upload,
delete, collapse + others.** reduced-motion safe. (Not claiming every pixel
tested.)

### Interface-wide motion + sizing
welcome stagger; logo breathing + light sweep; composer; chat; sidebar;
knowledge; non-interfering. **Composer `min-h-[165px] max-w-[1000px]`, pad,
rounded-2xl, glass, controls**; larger quick actions; sidebar; chat; responsive.

### Quality executed
vitest **97 passed** (+particle math + component + previous); eslint clean;
vue-tsc clean; vite build built; backend pytest unaffected; **Chrome CDP
visual+motion verified**; no console CORS; no backend change. 

### Checklist
- [x] inspect + docs (`FRONTEND_MOTION_PLAN`,`FRONTEND_REDESIGN_REPORT`,`PLAN`)
- [x] Canvas 2D rAF 3D particle-wave + image + reduced-motion + fallback +
      cleanup + perf + no-interaction
- [x] **Josefin Sans** + scale-up + responsive
- [x] **composer focus border removed** + accessible
- [x] **centralized button system** + per-action + every button + disabled
- [x] interface-wide animation + sizing
- [x] tests + lint + typecheck + build + **real Chrome motion verification**
- [ ] **pixel-perfect / readability screenshot QA NOT claimed** (no image
      input; recommend real browser visual review)

## Background Motion Correction & Chat Readability (this task) — targeted, no redesign

**Backend untouched.** Frontend-only. No API/WS/RAG/TurboVec/Groq/ingestion.
No new dep. No asset replacement. No destructive git. **Not** another redesign.

### Problem A fixed — no synthetic wave
Removed previous **Canvas 2D + requestAnimationFrame generated particle-wave**
+ `src/animation/particleWave.ts` + connecting lines/contours + synthetic
sine surface + mouse-distortion + perspective + extra competing layers;
removed associated canvas/math tests. **Only original particle-wave design.**

### Original image animated
`AnimatedParticleBackground.vue` → dedicated `.particle-background-image`
using EXACT `/assets/particle-wave-background.webp` (original `Pasted image.
png` + WebP **unchanged**; no new/replacement image; no content change);
**CSS `@keyframes backgroundFlow`** slow `translate3d` + minimal scale +
`alternate` smooth no reset/jump/flicker; no stretch; oversized no exposed
edges; `overflow:hidden` no overflow; `background-size:cover` no distortion;
opacity .55 atmosphere (not over-bright); readability overlay; **no Canvas, no
JS loop, no new layer-competing wave, no mouse distortion, no new dep**;
`transform`/`will-change`; `pointer-events:none`; `aria-hidden`;
**`prefers-reduced-motion`→static**; responsive. **Unrelated app animations
kept.** Duration ~60s starting value (tunable); not fixed requirement.

### Problem B fixed — chat readability
`.assistant-message-surface` (`MessageItem` + `style.css`): dark translucent
`rgba(8,9,12,.90)` + `backdrop-filter blur16` + border `.07` + `border-radius
18` + `padding 22 26`; ONE per assistant response; grows; no per-paragraph;
not fully transparent/opaque; readable w/ brightest bg; streaming readable;
markdown headings/spacing/lists/tables/citations ok. `.user-message-surface`
`rgba(29,30,34,.94)`. **code** `rgba(5,6,8,.97)` + border + `overflow-x` +
syntax/copy/lang; **sanitization untouched**. composer separate; **no bright
focus reintroduced**. Not making whole app opaque.

### Preserved
**Josefin Sans**; welcome; logo; **DevAssist**; sidebar; quick actions;
button animations; monochrome; responsive; backend/functionality; **no fake
controls**; no API change. 

### Verified (executed; honest)
vitest **92 passed**; eslint clean; vue-tsc clean; `vite build` built; backend
pytest unaffected. **Chrome headless CDP:** `hasCanvas:false`; original asset;
`backgroundFlow` `60s` running; `currentTime` advancing; screenshot pixel-diff
motion; `overflowX:false`; reduced→`animName:none`/`transform:none`/0 bg-anims;
Josefin. **Not** claiming pixel-perfect smoothness/readability screenshot QA
(no image input; recommend real-browser review); responsive code inspected.

### Docs updated
`FRONTEND_MOTION_PLAN.md`,`FRONTEND_REDESIGN_REPORT.md`,`PLAN.md`.
