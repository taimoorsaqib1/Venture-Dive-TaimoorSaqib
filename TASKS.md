# Tasks

The decomposed execution log. Tasks are sequenced so each one is small enough for a single agent run to complete, and each leaves the repo in a working state. Status updates land here as work progresses — this document and the repo stay in sync.

Status legend: `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked / revisited

Each task notes whether it was **AI-delegated** (agent wrote it end-to-end, I reviewed and corrected), **AI-paired** (agent drafted, I rewrote substantial parts), or **by hand** (I wrote it; agent did not contribute meaningfully).

---

## Phase 0 — Planning artefacts

- [x] **T-001** Read the brief end-to-end and identify hard requirements vs suggestions — *by hand*
- [x] **T-002** Draft `REQUIREMENTS.md` with functional / non-functional reqs, scope boundaries, assumptions, unilateral decisions — *AI-paired*
- [x] **T-003** Draft `DESIGN.md` with architecture diagram, contracts, prompt design, configuration, failure modes — *AI-paired*
- [x] **T-004** Draft this `TASKS.md` — *AI-paired*
- [x] **T-005** Confirm stack choices with reviewer (FastAPI + HTMX, Ollama llama3.2:3b, Qdrant) — *by hand*

---

## Phase 1 — Project scaffold

- [x] **T-010** Create directory layout: `app/`, `app/clients/`, `app/services/`, `app/routes/`, `app/templates/`, `tests/`, `tests/fixtures/`, `coverage/` — *AI-delegated*
- [x] **T-011** `pyproject.toml` with pinned deps — *AI-delegated*
- [x] **T-012** Dev/test deps: `pytest`, `pytest-cov`, `pytest-asyncio`, `respx`, `ruff` — *AI-delegated*
- [x] **T-013** `.gitignore` (Python, .env, .pytest_cache, htmlcov, qdrant_data, ollama_data) — *AI-delegated*
- [x] **T-014** `.env.example` covering every variable in `DESIGN.md` §6 — *by hand*
- [x] **T-015** `app/config.py` — `pydantic-settings` Settings class loading from env — *AI-delegated*
- [x] **T-016** `app/main.py` — FastAPI app factory, route registration, templates wiring (excluded from coverage per `DESIGN.md` §8) — *AI-delegated*

---

## Phase 2 — Domain models and protocols

- [x] **T-020** `app/models.py` — `Article`, `Section`, `Chunk`, `ScoredChunk`, `ArticleMeta` frozen dataclasses — *AI-delegated*
- [x] **T-021** `app/clients/protocols.py` — `WikipediaScraper`, `EmbeddingClient`, `VectorStore`, `LLMClient` Protocols — *AI-delegated*
- [x] **T-022** `app/exceptions.py` — typed `AppError` hierarchy with `status_code` and `user_message` on each subclass — *AI-delegated*
- [x] **T-023** Unit tests for model construction, equality, and typed exceptions — *AI-delegated*

---

## Phase 3 — Scraper

- [x] **T-030** HTML fixtures under `tests/fixtures/wiki/`: normal article, disambiguation page, too-short stub — *by hand*
- [x] **T-031** `app/clients/wikipedia_scraper.py` — `requests` + `bs4` impl with selector strips per `DESIGN.md` §3.1 — *AI-paired*
- [x] **T-032** Unit tests: section ordering, strip selectors, disambiguation raises, invalid URL raises, network error wrapped — *AI-delegated*
- [x] **T-033** Article ID derivation: `sha1(canonical_url)[:16]` ignoring query string and fragment — *AI-paired*

---

## Phase 4 — Chunker

- [x] **T-040** `app/services/chunker.py` — section-aware splitter with `tiktoken` cl100k_base token counts, overlap, `max_chunks` cap — *AI-paired*
- [x] **T-041** Unit tests: size/overlap invariants, truncation flag, empty section skipped, metadata preserved, overlap actually overlaps — *AI-delegated*

---

## Phase 5 — Clients (Ollama, Qdrant)

- [x] **T-050** `app/clients/ollama_llm.py` — `OllamaLLMClient.summarise()` + `.chat()` against `POST /api/chat`, temp 0.2 — *AI-delegated*
- [x] **T-051** `app/clients/ollama_embed.py` — `OllamaEmbeddingClient` against `POST /api/embed` (batched) — *AI-delegated*
- [x] **T-052** `app/clients/qdrant_store.py` — `QdrantVectorStore` with collection bootstrap, upsert by UUID-derived point ID, filtered search — *AI-paired*
- [x] **T-053** Unit tests with `respx` for httpx and `MagicMock` for qdrant SDK: happy path, transport error, malformed response — *AI-delegated*

---

## Phase 6 — Article metadata store

- [x] **T-060** `app/services/article_meta.py` — SQLite-backed store, schema bootstrap on init, save/get/delete, parent dir auto-create — *AI-delegated*
- [x] **T-061** Unit tests against in-memory SQLite — *AI-delegated*

---

## Phase 7 — Ingest and RAG services

- [x] **T-070** `app/services/ingest_service.py` — orchestrates scrape → chunk → embed → upsert → summarise → persist meta — *AI-paired*
- [x] **T-071** Unit tests with all clients faked (hand-rolled fakes, no `unittest.mock` magic for the business-logic surface) — *AI-delegated*
- [x] **T-072** `app/services/rag_service.py` — embed query → retrieve → score-threshold guard → assemble grounded prompt → call LLM — *AI-paired*
- [x] **T-073** Unit tests: top-K ordering, threshold refusal short-circuits LLM, prompt assembly includes section labels, refusal string is exact contract — *AI-delegated*

---

## Phase 8 — HTTP routes and templates

- [x] **T-080** `app/routes/index.py` — `GET /` renders `index.html` — *AI-delegated*
- [x] **T-081** `app/routes/ingest.py` — `POST /ingest` form handler, typed-error rendering — *AI-paired*
- [x] **T-082** `app/routes/chat.py` — `POST /chat` form handler, typed-error rendering — *AI-paired*
- [x] **T-083** Jinja templates: `index.html`, `summary_panel.html`, `chat_message.html`, `error.html`; HTMX targets `#summary-panel` and `#chat-log` — *AI-paired*
- [x] **T-084** `app/dependencies.py` — `@lru_cache` factories for each client + DI providers for services — *AI-paired*
- [x] **T-085** Route tests with `TestClient` and `app.dependency_overrides`: happy ingest, happy chat, refusal class, every typed error mapped to its status code — *AI-delegated*

---

## Phase 9 — Containerisation

- [x] **T-090** `Dockerfile` — multi-stage `python:3.12-slim`, virtualenv copy, non-root user, uvicorn entrypoint — *AI-delegated*
- [x] **T-091** `docker-compose.yml` — `qdrant`, `ollama`, one-shot `ollama-pull`, `app` with healthchecks and `depends_on` chain — *AI-paired*
- [x] **T-092** `.dockerignore` and `.env.example` aligned with compose env_file — *AI-delegated*

---

## Phase 10 — Integration test

- [x] **T-100** `tests/integration/test_end_to_end.py` — `@pytest.mark.integration`, opt-in via `RUN_INTEGRATION=1`, boots a local HTTP fixture server, exercises real Ollama + real Qdrant — *AI-paired*
- [x] **T-101** Document how to run integration tests in `README.md` — *by hand*

---

## Phase 11 — Coverage and quality gates

- [x] **T-110** `pyproject.toml` coverage config: exclude `main.py`, `templates/`, `dependencies.py`, `__init__.py` files; `fail_under = 85` — *AI-delegated*
- [x] **T-111** Run full suite: **87 tests pass, 99.13% line coverage** on non-excluded code — *by hand*
- [x] **T-112** Commit HTML coverage report under `coverage/htmlcov/` and text dump at `coverage/coverage_report.txt` — *by hand*
- [x] **T-113** `ruff check .` clean (B008 ignored — `Depends(...)` in defaults is FastAPI's idiom) — *AI-delegated*

---

## Phase 12 — Documentation and submission

- [x] **T-120** `README.md`: prerequisites, single-command run, test instructions, troubleshooting, known limitations — *AI-paired*
- [x] **T-121** `NOTES.md`: what I would change with another two days; what the AI got wrong and what it got right — *by hand*
- [ ] **T-122** Record a 2–4 minute walkthrough (or screenshots) — *by hand* — pending; instructions to capture are in README
- [ ] **T-123** Final pass: verify `.env` not committed, no API keys, sensible git history — *by hand* — pending until commit / push
- [ ] **T-124** Push to public repo, sanity-check clone-and-run — *by hand* — pending

---

## Outcome summary

| Metric | Value |
|---|---|
| Tests | **87 passing** (`pytest tests/unit`) |
| Coverage | **99.13%** line coverage on non-excluded code (threshold: 85%) |
| Lint | `ruff check` clean |
| Containers | 4 services in compose: `app`, `qdrant`, `ollama`, `ollama-pull` (one-shot) |
| LLM | `llama3.2:3b` via Ollama, local-only at runtime |
| Embeddings | `nomic-embed-text` via Ollama (768-dim) |
| Vector store | Qdrant with per-article filter, cosine similarity |
| Integration test | 1 (opt-in via `RUN_INTEGRATION=1`, exercises real wired stack) |

Files comprising the submission, at the repo root:

- `REQUIREMENTS.md`, `DESIGN.md`, `TASKS.md`, `README.md`, `NOTES.md`
- `pyproject.toml`, `Dockerfile`, `docker-compose.yml`, `.env.example`, `.gitignore`, `.dockerignore`
- `app/` — application source
- `tests/` — `unit/` (mocked) and `integration/` (opt-in real stack)
- `coverage/` — HTML report + text summary

---

## Notes on AI delegation

The split between *AI-delegated*, *AI-paired*, and *by hand* is a deliberate signal of where the agent earns its keep:

- **AI-delegated** is appropriate for mechanical, well-specified work: dataclass definitions, route boilerplate, transport mocks, dependency files. The agent writes; I read the diff for correctness.
- **AI-paired** is for tasks where intent matters more than syntax: scraper selectors that must survive Wikipedia's HTML, chunker logic where the invariant matters, service orchestration where ordering is load-bearing. The agent drafts, I rewrite the parts that don't match the design.
- **By hand** is for judgement calls and physical verification: choosing fixtures, smoke-testing in a browser, recording video, confirming cold-start behaviour. These are inputs to the system, not outputs of it.

What the agent got wrong and what I corrected is enumerated in `NOTES.md`.
