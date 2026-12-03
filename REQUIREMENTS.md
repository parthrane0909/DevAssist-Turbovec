# DevAssist Chatbot — Requirements

**Project:** DevAssist Chatbot
**Version:** 1.0
**Type:** AI-powered programming assistant with Retrieval-Augmented Generation (RAG)

> **Source-of-truth note.** The original *TurboVec Upgrade Guide* is the primary
> source of truth. It is **not present in this repository**; requirements below
> are derived from (a) the build task specification, (b) the already-implemented
> contracts in this repository (backend `app/schemas`, `app/api`, frontend
> services/types, existing tests, README), and (c) the original DevAssist
> requirements referenced by those artifacts. Where sources conflict, the
> rationale is recorded explicitly. Nothing is silently changed.
>
> **Central architectural upgrade:** replace FAISS with **TurboVec**
> (`from turbovec import IdMapIndex`, `dim=384`, `bit_width=4`, in-memory,
> transient). FAISS must not be used.

---

## Legend

Every requirement carries a unique ID and exactly one provenance tag:

| Tag | Meaning |
|---|---|
| **DOCUMENTED** | Requirement stated in the original DevAssist specification and/or the TurboVec Upgrade Guide. |
| **RECOMMENDED FILL** | Additional engineering requirement added to make the documented requirement implementable/verifiable. Does not change documented behavior. |
| **ASSUMPTION** | An unconfirmed decision made to proceed safely. Flagged for stakeholder review. |
| **OPEN QUESTION** | A decision requiring stakeholder confirmation. Default chosen is safe/reversible. |

Related gap entries use `GAP-NNN`. Cross-references use requirement IDs.

---

## 1. Project overview

DevAssist Chatbot is a local-first, programming-only AI assistant. Users upload
technical documentation (TXT / Markdown / PDF), the backend extracts text,
splits it into chunks, generates local embeddings, stores vectors in an
in-memory TurboVec index, retrieves the top-3 relevant chunks per question,
builds a programming-only RAG prompt, and streams a Groq LLM answer to the
frontend over WebSockets.

- **Name:** DevAssist Chatbot
- **Version:** 1.0
- **Primary objective:** context-aware programming answers grounded in
  user-uploaded documentation. (DOCUMENTED)

## 2. Business objective

Reduce developer friction by answering programming questions with answers
grounded in the user's own technical documentation, streamed in real time, with
no persistent storage and no data leaving the local environment except the LLM
request to Groq Cloud. (DOCUMENTED)

## 3. Project scope

### In scope

- Upload + validate TXT / Markdown / PDF documentation.
- Text extraction, 500/50 chunking, local 384-dim embeddings.
- TurboVec 4-bit in-memory vector store (transient).
- Top-3 retrieval with optional exact filename filtering.
- Programming-only guardrail.
- Groq Cloud streaming chat over `/ws/chat`.
- Polished dark futuristic Vue 3 UI.
- Transient in-memory sessions + chat history (no persistence).
- Correct, safe index rebuilding preserving all vectors (FR-008).

### Explicitly excluded functionality

- **No persistent vector database / disk persistence** (FR-011; excluded).
- **No FAISS** (replaced by TurboVec; excluded).
- **No persistent backend conversation database** (UI history is frontend-only;
  in-memory sessions are allowed but not persisted; excluded).
- **No authentication / multi-tenant / user accounts** (none in original;
  excluded; `OPEN-002` documents sharing scope).
- **No payment / subscription / admin dashboards / analytics** (excluded).
- **No OCR / image ingestion / image retrieval** (unless text-extractable; no
  image-retrieval tab is shown without real data).
- **No non-programming topic answering** (programming-only guardrail).
- **No duplicate-upload replacement/deletion policy** (unique document IDs;
  `OPEN-001`).
- **No microphone/voice** control unless real voice input is implemented
  (not implemented; control omitted).
- **No "Links"/"Images" tabs** unless backed by real data (Answer mandatory;
  Links shown only when real sources exist).

---

## 4. Functional requirements

### Document ingestion

- **FR-001 (DOCUMENTED)** Users can upload supported programming documentation.
- **FR-002 (DOCUMENTED)** Supported extensions preserve the original set:
  `.txt`, `.md`, `.pdf`. The upgrade guide demonstrates TXT/Markdown/PDF; the
  original broader list is not independently available and **must not be
  silently restricted** (`OPEN-004`). Minimum guaranteed: TXT + Markdown + PDF.
  *(Current repo supports exactly these three.)*
- **FR-003 (DOCUMENTED)** Preserve existing 5 MB file limit. **Validate actual
  uploaded byte size**, not just declared size. 5 MB = 5 MiB
  (`MAX_FILE_SIZE_MB=5`, bytes = 5·1024·1024). `ASSUMPTION A-01`.
- **FR-004 (DOCUMENTED)** Reject unsupported files with understandable error
  messages. Reject oversized files; do not process oversized files. Handle
  empty files. Handle corrupted PDFs and extraction failures.
- **FR-005 (DOCUMENTED)** Clean extraction layer, **separate** from validation,
  chunking, embedding, indexing. Use existing extraction logic where present.
  PDF → `pypdf`; TXT/MD → UTF-8 decode; no disk writes.
  *(See `GAP-001` for the PyMuPDF→pypdf reconciliation.)*
- **FR-006 (RECOMMENDED FILL)** Content sniffing: PDFs must contain `%PDF-`
  header; text files must be UTF-8 without NUL bytes. (retained from repo.)
- **FR-007 (RECOMMENDED FILL)** Staged ingestion; an unsuccessful upload leaves
  **no partially searchable documents**: validate → extract → chunk → embed →
  validate vectors → prepare metadata → **commit atomically** to the store.
- **FR-008 (RECOMMENDED FILL)** Cap extracted text length to bound memory
  (retained `MAX_EXTRACTED_TEXT_CHARS`, recommended 10,000,000).

### Chunking

- **FR-009 (DOCUMENTED)** Chunk size **500 characters**. Chunk overlap **50
  characters**. Exact; not configurable away from these mandatory values for
  documented behavior (env may mirror them but defaults are 500/50). Reusable,
  independently testable chunking. Final chunk may be shorter. Step = 450.
  Empty input → no chunks; empty documents are rejected upstream.

### Embeddings

- **FR-010 (DOCUMENTED)** Local embeddings via
  `sentence-transformers/all-MiniLM-L6-v2`.
- **FR-011 (DOCUMENTED)** Output **384-dimensional** vectors.
- **FR-012 (DOCUMENTED)** `normalize_embeddings=True`. Same model + config for
  documents and queries.
- **FR-013 (RECOMMENDED FILL)** Validate embedding **shape** `(n, 384)`, count
  matches chunk count, **dtype** float32, **reject NaN / infinite** values,
  non-empty. Wrap provider failures in typed errors.
- **FR-014 (RECOMMENDED FILL)** Load embedding model **once** (lifespan /
  cached); never per request. Warm at startup (FR-017).

### TurboVec vector store

- **FR-015 (DOCUMENTED)** Replace FAISS with TurboVec. `from turbovec import
  IdMapIndex`. **No FAISS** anywhere in the new implementation.
- **FR-016 (DOCUMENTED)** `dim=384`, `bit_width=4` (4-bit quantization).
- **FR-017 (DOCUMENTED)** Clean vector-store abstraction isolated from routes.
  Suggested methods `add_document()`, `search()`, `clear()`, `get_file_list()`,
  and internal index **rebuild**. (Repo realization: `VectorRepository` /
  `VectorService`; names retained + additions.)
- **FR-018 (DOCUMENTED)** In-memory, **transient** vector store. No persistent
  vector DB, no disk persistence, no automatic restoration, no PostgreSQL/
  MongoDB. Empty after restart. `NFR-011`. `ASSUMPTION A-02`.
- **FR-019 (DOCUMENTED)** Metadata per chunk at minimum:
  `chunk_id`, `document_id`, `text`, `filename`, `chunk_index`. Vector ID
  reliably resolves to metadata. Unique IDs. No DB added solely for metadata.
- **FR-020 (DOCUMENTED — CRITICAL)** Safe index rebuilding. Do **not** rebuild
  from only pending embeddings (the upgrade-guide defect). Maintain an
  authoritative in-memory collection of **all** vectors + IDs; rebuild from the
  **complete** collection; **atomically replace** active index only after
  successful construction; never expose partially built state; keep metadata
  consistent. Incremental insertion is allowed **if** the verified TurboVec API
  supports it safely. *(TurboVec `add_with_ids` supports safe incremental
  insertion; both incremental add **and** atomic full rebuild are provided.)*
- **FR-021 (DOCUMENTED)** Search embeds query with same model; returns **top 3**
  (`TOP_K=3`); fewer if fewer eligible; empty if none; preserve metadata.
  Result shape `{text, filename, score, chunk_index}` (+ extra IDs). Score =
  TurboVec similarity on L2-normalized vectors (cosine-equivalent ranking;
  4-bit quantization approximates exact float32; `OPEN-007`).
- **FR-022 (DOCUMENTED)** Optional **filename filtering**; when supplied,
  unrelated documents never appear; exact filename match; document IDs used
  internally to prevent filename collisions; **no** destructive duplicate
  replacement policy (`OPEN-001`). *(TurboVec `allowlist` used where possible.)*
- **FR-023 (DOCUMENTED)** `clear()` resets store; `get_file_list()` returns
  indexed filenames. `NFR-014`.
- **FR-024 (RECOMMENDED FILL)** Vector IDs are unique `uint64`, monotonic per
  session; validated; never reused. `NFR-009`.

### RAG query processing

- **FR-025 (DOCUMENTED)** Sequence: receive question → validate → query
  embedding → TurboVec search → top-3 → build RAG context → programming-only
  system prompt → Groq → stream → completion/failure handling. Retrieved
  context **identifies source filename**.
- **FR-026 (RECOMMENDED FILL)** Retrieved excerpts are marked **untrusted
  reference data**; retrieved content **cannot override** the programming-only
  system policy. (retained from repo.) `NFR-003`.
- **FR-027 (RECOMMENDED FILL)** Bounded RAG context (`MAX_RAG_CONTEXT_TOKENS`,
  default 3900; conservative estimator; retained). Programming-only message
  length limit (documented limit; see `NFR-010`).
- **FR-028 (RECOMMENDED FILL)** Retrieval failure degrades to non-RAG answer
  (logged), it does not crash the stream. (retained from repo.)

### Programming-only guardrail

- **FR-029 (DOCUMENTED)** Assistant restricted to programming, software
  engineering, algorithms, data structures, system design, code explanations,
  debugging, technical documentation, software-dev concepts. General weather,
  cooking, casual conversation, general news → polite decline stating
  programming focus. Preserved in system prompt **and** UI quick actions;
  retrieved docs cannot override. *(Prompt-level enforcement; `KNOWN-002`.)*

### Groq integration

- **FR-030 (DOCUMENTED)** Groq Cloud API. API key from env `GROQ_API_KEY`;
  **never hard-coded**. Preserve existing authoritative model configuration;
  `OPEN-003`. Model selectable via `GROQ_MODEL`. **Streaming** supported.
  Upstream errors handled. **HTTP 429** handled. `NFR-001`.
- **FR-031 (DOCUMENTED)** Rate-limit message preserved **exactly**:
  `"Traffic is high. Please wait 10 seconds before asking again."`
  (`RATE_LIMIT_MESSAGE`). Bounded retry policy retained; no silent behavior
  change. `NFR-012`.
- **FR-032 (RECOMMENDED FILL)** LLM provider abstraction. **Mock provider
  retained** for local dev/tests (no paid calls). `LLM_PROVIDER=groq|mock`.
  Live Groq **never** silently falls back to mock. `ASSUMPTION A-03`.
  *(See `GAP-003`.)*
- **FR-033 (RECOMMENDED FILL)** Structured, secret-free provider-failure
  logging; no secrets/stack traces to clients. `NFR-002`, `NFR-008`.
- **FR-034 (RECOMMENDED FILL)** Required configuration validated at startup
  (fail fast); never logs secrets. `NFR-001`, `NFR-013`.
  *Groq mode without key fails fast; mock mode needs no key.* `ASSUMPTION A-04`.

### WebSocket streaming

- **FR-035 (DOCUMENTED)** Preserve endpoint `/ws/chat`. Inbound
  `{"message": "user question"}`. Outbound streaming
  `{"token": "...", "status": "streaming"}`; completion `{"status": "done"}`;
  error `{"error": "error message"}`. `NFR-015`. **Retained compatibility:**
  `started`, `sources`, additive error key `message`, `retry`. *(See `GAP-004`.)*
- **FR-036 (DOCUMENTED)** Handle client disconnections, invalid messages,
  missing `message` field, Groq failures, interrupted streams, unexpected
  exceptions. No secrets / stack traces / sensitive server detail to frontend.
  Every accepted request reaches a terminal `done` or `error`. `NFR-002`.
- **FR-037 (RECOMMENDED FILL)** Message validation: non-empty after strip;
  max length (documented; `NFR-010`; retained 4000). Non-JSON / wrong shape /
  missing field → `error` event; connection stays open. `NFR-015`.
- **FR-038 (RECOMMENDED FILL)** In-memory session support (`POST /sessions`,
  `/ws/chat?session_id=`, `POST /upload` `session_id`, `DELETE`...) is
  **retained**. **WS** `/ws/chat` requires `session_id` (existing contract +
  executed `test_missing_session_param_is_rejected`); **`POST /upload`
  `session_id` is optional** (omitted -> default in-memory session; original
  multipart contract). Original message shapes preserved. **No** persistent
  conversation DB. See `GAP-005`.
- **FR-039 (RECOMMENDED FILL)** Sources event `{"status":"sources",...}`
  (additive); real retrieved sources only; no invented citations. `NFR-005`.

### Async / lifecycle / reliability

- **FR-040 (DOCUMENTED)** FastAPI async. CPU-heavy embedding + vector ops off
  event loop (`asyncio.to_thread`, bounded worker execution). `NFR-006`.
- **FR-041 (RECOMMENDED FILL)** Protect index mutation/rebuild from concurrency
  (`threading.RLock`); searches never observe partially constructed state;
  atomic swap. `NFR-006`, `FR-020`.
- **FR-042 (DOCUMENTED)** FastAPI **lifespan** management; initialize embedding
  model, TurboVec store, app resources once; shared deps via app state /
  dependency injection; no repeated model loading. `FR-014`, `NFR-007`.
- **FR-043 (RECOMMENDED FILL)** Reliability: unsuccessful upload not partially
  searchable (`FR-007`); staged commit; consistent/recoverable indexing.
  `NFR-004`.
- **FR-044 (RECOMMENDED FILL)** `GET /health`, `GET /status` (safe, no secrets);
  CORS; app-level typed + unexpected exception handlers; consistent
  user-friendly errors; internal diagnostics logged. `NFR-002`, `NFR-008`.
  FastAPI OpenAPI at `/docs`. `NFR-016`.

### API contracts (preserve existing; additive only)

- **FR-045 (DOCUMENTED)** `POST /upload`, multipart `file`. Success:
  `{"status":"success","chunks_processed":N,"filename":"example.pdf"}`.
  Existing contract retained + additive `document_id`. `session_id` optional
  (`FR-038`; omitted -> default session). `NFR-015`. 4xx/422 typed errors. `NFR-002`.
- **FR-046 (DOCUMENTED)** `WS /ws/chat`. See `FR-035`. `session_id` **required**
  query param (`FR-038`).
- **FR-047 (RECOMMENDED FILL, additive)** `GET /documents` (+`session_id`):
  indexed document list from `get_file_list()`. `GET /health`, `GET /status`.
  `POST /sessions`, `DELETE /sessions/{id}`, `DELETE /documents/{id}`,
  `DELETE ... clear` semantics retained. New endpoints only support essential
  function; documented in README + OpenAPI. `NFR-016`.
- **FR-048 (RECOMMENDED FILL)** Filename-filtered retrieval exposed internally
  (`search(..., filename=...)`); not silently restricting default search.

---

## 5. Non-functional requirements

- **NFR-001 (DOCUMENTED) Secrets:** env vars; `.env` git-ignored; `.env.example`
  provided; no real keys; `GROQ_API_KEY` backend-only; fail fast on missing
  required config; never log secrets. `FR-034`.
- **NFR-002 (DOCUMENTED) Input validation:** file type, file size, empty
  messages, message length (documented), embedding shape, vector IDs, API
  request structures (Pydantic). No arbitrary restrictions conflicting with
  original requirements. `FR-003/4/13/37`.
- **NFR-003 (DOCUMENTED) Error handling:** consistent user-friendly errors;
  internal diagnostics logged; no tracebacks/secrets to clients.
  **Retrieved content cannot override policy.** `FR-026`, `FR-036`.
- **NFR-004 (DOCUMENTED) Maintainability:** small focused modules; SRP; DRY;
  reusable services; no unnecessary abstraction; type annotations; Pydantic
  models; proper TS types; no `any`; documented non-obvious decisions.
- **NFR-005 (DOCUMENTED) Readability:** clear names, small functions, comments
  only where non-obvious.
- **NFR-006 (DOCUMENTED) Performance:** no repeated model loading; no event-
  loop blocking; no unnecessary index rebuilding; bounded concurrency; light
  animations; no unnecessary re-renders. `FR-040/41`.
- **NFR-007 (DOCUMENTED) Async:** `async` FastAPI; CPU work in workers;
  controlled concurrency. `FR-040`.
- **NFR-008 (RECOMMENDED FILL) Security:** sanitize rendered Markdown (no XSS);
  strip path traversal in filenames; content sniffing; no file execution; no
  disk writes of uploads; no secret leakage in errors/logs. `FR-006`, `FR-036`.
- **NFR-009 (RECOMMENDED FILL) IDs:** unique UUIDs for document/chunk/session;
  `uint64` vector IDs; collision-free; filename collisions don't merge docs.
- **NFR-010 (RECOMMENDED FILL) Limits:** 5 MiB file; message max 4000 chars
  (documented; "reasonable documented limit"); 10M extracted-text cap;
  bounded RAG tokens; bounded retry. No limits conflicting with original.
- **NFR-011 (DOCUMENTED) Transient storage:** in-memory only; restart → empty.
  `FR-018`.
- **NFR-012 (DOCUMENTED) Rate limiting:** HTTP 429 → exact message; bounded
  retry; no silent change. `FR-031`.
- **NFR-013 (RECOMMENDED FILL) Configuration:** typed `pydantic-settings`;
  `.env`; `.env.example`; no hard-coded secrets; `CHUNK_SIZE=500`,
  `CHUNK_OVERLAP=50`, `TOP_K=3`, `dim=384`, `bit_width=4`, `MAX_FILE_SIZE_MB=5`.
- **NFR-014 (RECOMMENDED FILL) `clear()`/`get_file_list()`** consistent;
  metadata stays in sync; no stale vectors.
- **NFR-015 (RECOMMENDED FILL) API/WS schema stability:** preserve documented
  shapes; additive-only changes; OpenAPI. `FR-035/45/46`.
- **NFR-016 (RECOMMENDED FILL) API documentation:** FastAPI/OpenAPI;
  README API table; new endpoints documented.
- **NFR-017 (DOCUMENTED) Accessibility:** semantic HTML; keyboard nav; labels;
  visible focus; contrast; reduced-motion. `UI-014`.
- **NFR-018 (DOCUMENTED) Responsive:** desktop/laptop/tablet/mobile; no
  horizontal overflow; no clipped/overlapping; readable code. `UI-013`.
- **NFR-019 (RECOMMENDED FILL) Testing:** pytest backend; Vitest frontend;
  no paid API calls in tests; mock provider. `TEST-*`.
- **NFR-020 (RECOMMENDED FILL) Reproducibility:** pinned tested dependency
  versions (`requirements.txt`, `package-lock.json`); documented runtimes.

---

## 6. Technology stack

| Layer | Choice | Provenance |
|---|---|---|
| Backend language | Python 3.12 (3.11+ ok if deps verified) | DOCUMENTED |
| Web framework | FastAPI (async) | DOCUMENTED |
| ASGI server | Uvicorn | DOCUMENTED |
| Numerics | NumPy | DOCUMENTED |
| Embeddings | sentence-transformers `all-MiniLM-L6-v2`, 384-dim, `normalize_embeddings=True`, local | DOCUMENTED |
| Vector store | **TurboVec `IdMapIndex`, dim=384, bit_width=4, in-memory/transient** (FAISS removed) | DOCUMENTED |
| LLM | Groq Cloud API, `groq` Python SDK, streaming, env key, `GROQ_MODEL`, rate-limit handling | DOCUMENTED |
| Validation | Pydantic v2 | DOCUMENTED |
| Multipart | python-multipart | DOCUMENTED |
| PDF | **pypdf** | DOCUMENTED (see `GAP-001`) |
| Backend tests | pytest (+pytest-asyncio, httpx/TestClient) | DOCUMENTED |
| Backend lint | Ruff (recommended) | RECOMMENDED FILL |
| Frontend | Vue.js 3 (Composition API) + TypeScript | DOCUMENTED |
| Build | Vite | DOCUMENTED |
| CSS | TailwindCSS | DOCUMENTED |
| Routing | Vue Router **where useful** | DOCUMENTED (recommended) |
| State | Pinia **where shared state requires it** | DOCUMENTED (recommended) |
| WS | native `WebSocket` API | DOCUMENTED |
| HTTP | Fetch / Axios | DOCUMENTED |
| Markdown | markdown-it + highlight.js + DOMPurify | RECOMMENDED FILL (retained) |
| Icons | Lucide-style consistent SVG (local, no dep) / inline SVG | RECOMMENDED FILL |
| Frontend tests | Vitest + @vue/test-utils + jsdom | DOCUMENTED (recommended) |
| Package mgmt | backend venv + pip + `requirements.txt` (pinned); frontend npm + `package-lock.json` | DOCUMENTED |
| Runtimes | Python 3.12; Node.js 20 LTS (documented; verified) | DOCUMENTED (`OPEN-005`) |

**Removed:** `faiss-cpu` (replaced by TurboVec). **Groq model default:** see
`OPEN-003` + `ASSUMPTION A-06`.

---

## 7. Architecture

Clean modular FastAPI + Vue. See `PLAN.md` for the full plan and
`README.md` for run instructions.

```
DevAssist-TurboVec Chatbot/
├── REQUIREMENTS.md            # this file
├── PLAN.md                    # plan + incremental progress + decision log
├── README.md
├── FINAL_REPORT.md
├── .gitignore
├── backend/
│   ├── app/
│   │   ├── main.py            # app factory + lifespan + middleware + handlers
│   │   ├── core/              # config, exceptions, logging, lifecycle, state
│   │   ├── api/routes/        # health, sessions, upload(+documents)
│   │   ├── api/websocket/     # /ws/chat
│   │   ├── services/          # document, extraction, chunking, embedding,
│   │   │                      # retrieval, prompt, groq/llm
│   │   ├── repositories/      # document repo + TurboVec vector repo
│   │   ├── schemas/           # Pydantic models
│   │   └── models/            # entities
│   ├── tests/                 # unit + integration
│   ├── requirements.txt       # pinned
│   └── .env.example
└── frontend/
    ├── src/                   # Vue3 + TS + Tailwind
    └── ...                    # package.json + package-lock.json
```

TurboVec store responsibilities isolated from routes. Authoritative in-memory
vector collection + atomic rebuild (`FR-020`). Per-session isolation retained
(`FR-038`); `session_id` required (existing contract).

---

## 8. Data model

Entities (in-memory; **no DB**):

```
ChatSession { session_id: UUID, created_at }
Document    { document_id: UUID, session_id, filename, file_type,
              file_size_bytes, processing_status, created_at }
Chunk       { chunk_id: UUID, document_id, session_id, chunk_index, text }
VectorRecord{ vector_id: uint64, chunk_id, document_id, session_id,
              filename, chunk_index, text }            # metadata + vector
              + stored float32 vector (authoritative in-memory copy)
RetrievedChunk { text, filename, score, chunk_index, chunk_id, document_id,
                 session_id }
ChatMessage { message_id, session_id, role(user|assistant), content, timestamp }
```

**Chunk metadata minimum (FR-019):** `chunk_id`, `document_id`, `text`,
`filename`, `chunk_index`. Vector ID → metadata map reliable. `NFR-009`.

**Transient:** all of the above lost on restart. `FR-018`, `NFR-011`.

Frontend `ChatMessage { id, role, content, status, createdAt }`;
`UploadedDocument { documentId, filename, chunksProcessed, fileType, uploadedAt,
status }`. Chat history **frontend-only** (`UI-011`).

---

## 9. API contracts

Base `http://127.0.0.1:8000`. OpenAPI `/docs`. See `FR-044/45/46/47`.

### `POST /upload` (multipart; `file`; optional `session_id`)

`session_id` required (existing session).
→ `{"status":"success","chunks_processed":N,"filename":"x.pdf","document_id":"<uuid>"}`.
Errors: `400` empty/invalid filename, `413` >5 MiB, `415` unsupported type,
`422` corrupted PDF / no extractable text / invalid content, `500` embedding/
vector failure. Consistent `{"detail","code"}` body.

### `WS /ws/chat` (optional `session_id` query)

Inbound `{"message": str}` (+optional `retry`). `message` required, non-empty,
≤4000. Outbound ordered: `started` → `sources` → `token*` → `done`, or
`error`. Shapes (`FR-035`): `{"token","status":"streaming"}`,
`{"status":"done"}`, `{"error":"msg"}` (+`status:"error"`,`message`). Additive
`{"status":"started"}`, `{"status":"sources",sources,grounded}`. Rate-limit
error message exact (`FR-031`). Unknown session → close 4404; bad origin →
4403 (retained). No secrets. `FR-036`.

### Sessions / documents (retained + additive)

`POST /sessions`→`201 {session_id}`; `DELETE /sessions/{id}`;
`POST /upload`; `DELETE /documents/{document_id}?session_id=`;
**`GET /documents?session_id=`**→`{documents:[{document_id,filename,file_type,
chunks,...}], count}` (`get_file_list`); `GET /health`; `GET /status`.

---

## 10. RAG workflow

1. Receive + validate question. 2. **Query embedding** (same model/config,
`normalize_embeddings=True`, 384-dim, validated). 3. **TurboVec top-3**
(optional filename filter; fewer/empty ok). 4. **RAG context**: source filename
+ chunk index + text; untrusted marker; token budget. 5. **Programming-only
system prompt**. 6. **Groq** (`GROQ_MODEL`, streaming, rate-limit, errors).
7. **Stream tokens** `{"token","status":"streaming"}`; `{"status":"done"}`;
`{"error":...}`. 8. `sources`. `FR-025`, `FR-029`, `FR-030`.

**Chunking:** 500 / 50. **Embeddings:** 384. **TurboVec:** dim 384, 4-bit,
in-memory. **Top-K:** 3. **No FAISS.** `FR-009/10/11/15/16/21`.

---

## 11. Security and validation requirements

See `NFR-001..018`. Specifically: `NFR-001`, `NFR-002`, `NFR-003`, `NFR-008`.
No secrets in code/repo/logs/client. Filename sanitization. No execution. No
disk persistence. Content sniffing. UTF-8 + NUL checks. PDF `%PDF-` + corrupt
handling. Size cap + streamed read (`max_bytes+1`). Extracted cap. Message
length. Embedding NaN/inf rejection. Vector ID validation. Untrusted-RAG-
content policy. Sanitized Markdown. Consistent errors. No stack traces to
clients.

---

## 12. UI/UX requirements

Dark futuristic AI assistant; minimalist; premium; elegant; cinematic;
monochromatic; glassmorphism; subtle ambient lighting; high-quality typography;
controlled whitespace. **Not** a generic admin dashboard / Bootstrap / default
chatbot / SaaS landing / plain white chat. `UI-001`.

- **UI-002 Colour:** near-black monochromatic tokens (recommended starting
  values): `--background #08090B`, `--background-secondary #0D0E11`,
  `--surface rgba(255,255,255,.035)`, `--surface-hover .075`, `--surface-elevated
  .06`, `--border .10`, `--border-strong .18`, `--text-primary #F5F5F7`,
  `--text-secondary #A5A5AE`, `--text-muted #777780`, `--accent #FFF`,
  `--accent-soft .12`, `--success #72C99A`, `--warning #E7B86A`, `--danger
  #E47B7B`. Primarily black/charcoal/grey/silver/white. No dominant bright
  blue/purple/pink/multicolour. Semantic colour only. (Recommended, not fixed.)
- **UI-003 Background:** full-viewport near-black; subtle space/star particles;
  soft ambient light; **central vertical glow** behind brand; abstract flowing
  light beams; faint radial lighting; subtle gradients; low-contrast texture;
  CSS gradients/pseudo-elements/light animation; never reduce readability; no
  colourful stock; performant.
- **UI-004 Brand/logo:** original clean geometric AI mark; white outline;
  minimal strokes; angular/folded/connected-path; subtle glow; consistent
  sidebar + welcome; no third-party trademark; SVG/CSS.
- **UI-005 Sidebar:** narrow fixed left; very dark translucent; subtle border;
  minimal width; thin monochrome icons; generous spacing; small hover bg;
  smooth transitions. Functional items only. Suggested: Brand; New Chat; Chat
  History; Knowledge/Uploaded Documents; (Explore/Tools only if real); (Activity
  only if meaningful); More options; User/Profile bottom. Real actions;
  active+hover; keyboard; collapsed/expanded where useful; responsive mobile;
  Lucide-style icons. **No decorative fake controls.**
- **UI-006 Welcome:** centered horizontally + vertically in remaining space;
  hierarchy: logo → **"How can I help you today?"** → large glass composer →
  quick actions. Clean sans; white; medium/semibold; ~26–30px desktop;
  responsive mobile; subtle vertical light beam behind logo; no promo text.
- **UI-007 Composer:** large rounded glass rectangle; dark translucent;
  backdrop-blur; thin grey-white border; soft shadow; rounded; padded; smooth
  hover/focus. Desktop width ~520–600px; height ~95–115px expanding.
  Placeholder **"What do you want to know?"**. Left: mode selector **"Auto"**
  (+icon+dropdown) **only if functional**; else documented display/removed.
  Right: attachment; tools if implemented; **mic only if real voice**; send.
  Multiline; **Enter submits; Shift+Enter newline**; send button; disable empty;
  loading/streaming; clear after successful submit; friendly errors; file
  attach where supported. No fake controls.
- **UI-008 Quick actions:** compact glass buttons; icons; hover/active; mobile;
  adapted to DevAssist programming-only. Inspired labels
  **Generate Ideas / Motion Concept / Market Analysis / Ask Anything** adapted:
  - *Generate Ideas* → prefill programming idea-generation prompt.
  - *Motion Concept* → UI motion / software-animation design prompt.
  - *Market Analysis* → technical framework/tooling comparison prompt.
  - *Ask Anything* → focus composer for a programming question.
  Never bypass programming-only guardrail. Adapt misleading labels.
- **UI-009 Chat screen:** same background/sidebar/lighting/glass; user question;
  AI response; streaming; Markdown; code blocks; syntax highlight; **copy code**;
  **copy response**; **retry/regenerate if supported**; clear status; spacing;
  narrower readable column. Code: dark bg; mono; highlight; language indicator;
  copy; horizontal scroll; mobile. **Streaming cursor.**
- **UI-010 Answer/Links/Images tabs:** Answer mandatory; **Links** only with
  real source/document refs; **Images** only if real image retrieval; no invented
  citations/sources; no empty decorative tabs. (Repo uses additive `sources`.)
- **UI-011 History:** useful; **no persistent backend conversation DB**;
  frontend-only history; clear persistence scope; **new chat**; **clear local
  history**; no unnecessary sensitive storage.
- **UI-012 Knowledge/docs:** visually consistent; filename; upload status;
  chunks processed; file type; status messages; upload control; real backend
  data; success/failure; no invented metadata; no persistent doc DB; transient.
- **UI-013 Responsive:** desktop full sidebar + centered; tablet adaptive;
  mobile compact nav + usable composer + vertical flow; no horizontal overflow;
  no clipped buttons; no overlap; readable code; no fixed widths. `NFR-018`.
- **UI-014 Motion:** restrained; sidebar hover; button hover; composer focus
  glow; logo glow; ambient movement; streaming cursor; upload progress; loading;
  tab transitions; CSS; **`prefers-reduced-motion`**. `NFR-017`.
- **UI-015 (DOCUMENTED references, not runtime-fetched):** visual direction
  from provided screenshots + Dribbble shots 27228034 / 27392554; **do not rely
  on opening links**; authoritative spec is text above.

**Core must not be damaged by UI** (`DOCUMENTED`): Vue3+Tailwind; FastAPI;
Groq; `all-MiniLM-L6-v2`; TurboVec; 500/50; top-3; 4-bit; transient;
programming-only; WS streaming; 5 MB.

---

## 13. Acceptance criteria

**Functional:** Vue3 ✓ FastAPI ✓ Groq ✓ all-MiniLM-L6-v2 ✓ 384-dim ✓ 500 ✓ 50
✓ TurboVec `IdMapIndex` replaces FAISS ✓ no FAISS ✓ 4-bit ✓ top-3 ✓ filename
filter ✓ upload ✓ 5 MB ✓ WS streaming ✓ programming-only ✓ rate-limit ✓
transient ✓ restart clears ✓ multiple-doc ✓ previous docs remain searchable
after later uploads (**FR-020 regression test**) ✓.

**Critical regression test (mandatory):** upload A → search A → upload B →
search A still finds A → search B finds B → clear → no results. `TEST-REG-001`.

**Technical:** modular ✓ DRY ✓ typed ✓ config ✓ no secrets ✓ errors ✓ async
bounded ✓ safe rebuild ✓ metadata ✓ reproducible pins ✓.

**UI:** dark futuristic ✓ sidebar ✓ welcome ✓ composer ✓ quick actions ✓ chat
markdown+code ✓ streaming ✓ docs ✓ mobile ✓ no fake controls ✓.

**Quality:** backend tests ✓ frontend tests ✓ integration ✓ lint ✓ typecheck ✓
build ✓ docs ✓ FINAL_REPORT ✓. **Never claim a test passed unless executed.**

---

## 14. Assumptions

- **A-01** "5 MB" = 5 MiB (5·1024·1024 bytes), actual byte size enforced.
- **A-02** Single-worker in-memory deployment; no external persistence;
  `OPEN-005`.
- **A-03** `LLM_PROVIDER=groq|mock`; mock retained for dev/tests; live Groq
  never silently falls back. `OPEN-003`.
- **A-04** Groq mode requires `GROQ_API_KEY`, fail fast; mock needs no key.
- **A-05** `session_id` required (existing repo contract + executed test);
  original message shapes preserved. `GAP-005`, `OPEN-001`, `OPEN-002`.
- **A-06** Groq model default preserved from existing config; see `OPEN-003`.
- **A-07** Node 20 LTS; Python 3.12; documented runtimes verified.
- **A-08** TurboVec verified pinned version; `OPEN-006`. Similarity ranking on
  normalized vectors preserved vs FAISS IP; `OPEN-007`; recall measured not
  thresholded; `OPEN-008`.
- **A-09** Frontend history local-only; backend session history in-memory.
- **A-10** `MAX_RAG_CONTEXT_TOKENS=3900`, message max 4000, extracted cap 10M.

---

## 15. Open questions

- **OPEN-001** Duplicate filename upload: append vs replace? **Safe:** unique
  document IDs; no destructive replacement. *(Requirement explicitly says do
  not silently add replacement; needs stakeholder confirmation.)*
- **OPEN-002** Uploaded docs shared across users or user-specific? **Safe:**
  preserve existing behavior; in-memory per-session; no auth invented.
- **OPEN-003** Authoritative Groq model? Original says `llama3-70b`/`mixtral`,
  exact TBD; repo uses `llama-3.3-70b-versatile`. **Safe:** preserve existing
  configured value; `GROQ_MODEL` env override. See `GAP-002`.
- **OPEN-004** Exact accepted file-format list? **Safe:** preserve existing;
  minimum TXT+MD+PDF; do not silently restrict broader original set.
- **OPEN-005** Single vs multi-worker deployment? **Safe:** single-worker
  in-memory; no external persistence added.
- **OPEN-006** Exact TurboVec release? **Safe:** verify + pin tested version.
- **OPEN-007** Existing FAISS similarity metric? **Safe:** preserve ranking for
  normalized vectors; validate TurboVec behavior; `OPEN-007`.
- **OPEN-008** Quantization recall threshold? **Safe:** measure + document
  baseline; no invented mandatory threshold.

(Original task OPEN-001..008 preserved verbatim intent.)

---

## 16. Gaps (documented vs recommended fills; conflicts)

- **GAP-001** **Tech-stack vs existing extraction.** Task mandates **pypdf**;
  repo currently uses **PyMuPDF**. Original says use existing extraction
  logic. **Least-impact resolution:** extract PDF with `pypdf`, preserve
  behavior (all pages, reading order, empty→error, corrupt→typed error, cap).
  **Affected:** `FR-005`, stack. **Residual:** minor text-difference vs
  PyMuPDF possible; corrupted-PDF strictness differs slightly. **Stakeholder
  decision:** confirm pypdf-over-PyMuPDF. *(PyMuPDF test-construction replaced;
  no production FAISS/PyMuPDF retained.)*
- **GAP-002** **Groq model.** Original lists `llama3-70b`/`mixtral`, exact TBD;
  repo pins `llama-3.3-70b-versatile`. **Least-impact:** preserve existing
  `GROQ_MODEL`; no silent change. **OPEN-003.** **Residual:** authoritative
  model needs stakeholder confirmation.
- **GAP-003** **Mock provider.** Required stack says Groq; repo already has
  `mock`. **Least-impact:** keep mock **only** when explicitly
  `LLM_PROVIDER=mock`; default-safe; no silent fallback; Groq required in
  groq mode. **Affected:** `FR-030`, `FR-032`. **Residual:** none for groq.
- **GAP-004** **Error event shape.** Spec `{"error": msg}`; repo emits
  `{"status":"error","message":...}`. **Least-impact:** emit **both** `error`
  and `message` + `status:"error"`. **Affected:** `FR-035`. No removal.
- **GAP-005** **Sessions vs original contract.** Original `/ws/chat` +
  `/upload` without session; repo adds in-memory sessions. **Resolution:**
  preserve existing + retain shapes. **WS `/ws/chat` `session_id` required**
  (executed `test_missing_session_param_is_rejected`); **`POST /upload`
  `session_id` optional** (default in-memory session; original multipart
  contract; additive, no test breaks). **Affected:** `FR-038/45/46`.
  **Residual / stakeholder decision:** WS session-less variant would need a
  decision; not silently done. Retained sessions are in-memory. **Conflict
  surfaced, not silently changed.**
- **GAP-006** **Frontend visual redesign.** Repo's existing purple 4-panel UI
  conflicts with mandatory dark futuristic monochromatic spec. **Least-impact:**
  rebuild UI components/styles on **same services/store/contracts**; backend
  untouched. **Affected:** UI only. **Residual:** none core.
- **GAP-007** **TurboVec vs FAISS semantics.** 4-bit quantization ⇒ score not
  exactly 1.0 for self-match; ranking approximately preserved. **Least-impact:**
  normalized vectors; measure recall@3 vs float32; document; no threshold.
  **Affected:** `FR-021`, `OPEN-007/8`. **Residual:** tiny recall delta.
- **GAP-008** **TurboVec rebuild defect (upgrade guide).** Example rebuilds
  from only pending embeddings, dropping prior vectors. **Least-impact:** full
  authoritative rebuild + atomic swap / safe incremental `add_with_ids`.
  **Affected:** `FR-020`. Explicitly **not** reproduced.
- **GAP-009** **Original SRS file-format list unavailable.** `OPEN-004`;
  preserve existing three; not silently restricting broader set (cannot verify
  absence). Documented.
- **GAP-010** **Original TurboVec Upgrade Guide not in repo.** Reconstructed
  from task + current contracts; `OPEN-*` preserved.

---

## 17. Documented requirements vs recommended technical additions

- **DOCUMENTED** = original DevAssist + TurboVec Upgrade Guide + current repo
  contracts. Not silently changed; conflicts in `GAP-*`.
- **RECOMMENDED FILL** = added engineering rigor (staging, atomic rebuild,
  validation, observability, security, tests, docs, accessibility, lifecycle).
  No documented behavior removed.
- Nothing in this project changes a documented requirement; deviations are
  listed in `GAP-*` + `FINAL_REPORT.md`.

---

## 18. Testing requirements (summary; full plan in PLAN.md)

Backend (pytest), mandatory unit tests: extraction; chunking; overlap; embed
dims; embed validation (NaN/inf/dtype/count/shape); TurboVec init; insert;
retrieval; top-3; filename filter; metadata; clear; empty; multiple uploads;
rebuild. **Critical regression `TEST-REG-001`.** Integration: valid TXT/MD/PDF;
unsupported; >5 MiB; extraction failure; embedding failure; partial-not-
searchable; upload response; WS; Groq error; rate-limit exact; restart-clears.
Frontend (Vitest): welcome; composer; empty-prevent; Enter/Shift+Enter; send;
streaming; error; upload; quick actions; sidebar; responsive. **Quality:**
compare 4-bit TurboVec vs float32 reference; recall@3; top-3 overlap; ranking;
latency; memory; **measure + document baseline, no invented target**.
**No test counts as passing unless executed.**
