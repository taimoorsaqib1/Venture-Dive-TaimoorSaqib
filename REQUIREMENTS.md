# Requirements

My interpretation of the VentureDive take-home brief. This document is the source of truth for what is in scope and what is not. It captures unilateral decisions and the reasoning behind them so a reviewer does not have to guess.

---

## 1. Product summary

A single-page web application that lets a user:

1. Paste a Wikipedia article URL.
2. See a concise, LLM-generated summary of that article.
3. Ask follow-up questions in a chat box and receive answers grounded in the article's content via Retrieval-Augmented Generation (RAG).

The app is intentionally narrow. One article at a time. No accounts. No history. No analytics.

---

## 2. Functional requirements

### 2.1 Ingestion
- **FR-1** The app accepts a URL via a form on the landing page.
- **FR-2** The app validates the URL points to a Wikipedia article (`*.wikipedia.org/wiki/<title>`). Non-Wikipedia URLs are rejected with a user-visible error.
- **FR-3** The app scrapes the article's main body (paragraphs and section headings). References, infoboxes, navigation, "See also", and "External links" are excluded — they add noise without grounding value for chat.
- **FR-4** If the article is empty, a redirect, or a disambiguation page, the app surfaces a clear error and does not ingest.
- **FR-5** Re-ingesting the same URL replaces the existing vectors for that article rather than duplicating them.

### 2.2 Summarisation
- **FR-6** After scraping, the app generates a summary of approximately 150–250 words using the local LLM.
- **FR-7** The summary is displayed above the chat box. It is not re-generated per question.

### 2.3 Chunking & embedding
- **FR-8** The scraped article is split into overlapping chunks (~512 tokens, ~64 token overlap) with section heading preserved as metadata.
- **FR-9** Each chunk is embedded with a local embedding model and stored in the vector DB alongside its metadata (`article_id`, `section`, `chunk_index`, `source_url`).

### 2.4 Retrieval & chat
- **FR-10** A chat box below the summary lets the user submit a question.
- **FR-11** On each question, the app retrieves the top-K (default K=5) most similar chunks for the current article and passes them as context to the LLM.
- **FR-12** The LLM is instructed to answer **only** from the provided context. If the answer is not present, it must say so rather than fall back to general knowledge.
- **FR-13** The chat answer is rendered below the question. Conversation history is kept in the page during the session but is not persisted server-side.

### 2.5 Error surfaces
- **FR-14** Bad URL, non-Wikipedia URL, network failure, empty article, LLM unreachable, and vector store unreachable each produce a distinct, user-readable error — not a stack trace.

---

## 3. Non-functional requirements

- **NFR-1 — Local LLM only in the running app.** Summarisation and chat call a locally-deployed model via Ollama. No OpenAI / Anthropic / Gemini / hosted inference in the running application.
- **NFR-2 — Single-command bring-up.** `docker compose up` brings the app, the vector DB, and the LLM runtime online. First boot pulls the model automatically.
- **NFR-3 — No secrets in the repo.** All configuration is via environment variables; `.env.example` documents them.
- **NFR-4 — ≥85% line coverage** on application code. Entrypoint, framework glue, and generated boilerplate are excluded with the exclusions called out in the coverage config.
- **NFR-5 — Meaningful tests.** LLM and vector DB are mocked at the unit layer. At least one integration test exercises the real wired stack.
- **NFR-6 — Swappable abstractions.** The LLM client, embedding client, and vector store sit behind small interfaces. Swapping Ollama for vLLM or Qdrant for Chroma should not touch business logic.
- **NFR-7 — Reproducible build.** Pinned dependency versions. Deterministic container images.
- **NFR-8 — Reasonable image sizes.** Multi-stage Python build; slim base; no model weights baked into the app image.

---

## 4. In scope

- Wikipedia article ingestion (English Wikipedia primary; other language subdomains accepted if the scraping selectors hold).
- Summary generation with the local LLM.
- Section-aware chunking, local embedding, vector storage.
- Retrieval-grounded chat over the current article.
- HTMX-based single-page UI (URL form → summary → chat).
- Dockerised stack: app + Qdrant + Ollama, brought up with one command.
- Unit tests (LLM + vector store mocked) and one integration test against the real stack.
- Three planning documents (`REQUIREMENTS.md`, `DESIGN.md`, `TASKS.md`), a `README.md` with run instructions, a coverage report, and screenshots / short recording.

---

## 5. Out of scope

These were tempting and are deliberately excluded. The brief explicitly warns against scope creep.

- User accounts, authentication, authorisation.
- Multi-article history, conversation persistence, bookmarking.
- Streaming token-by-token chat output (polling / single-response is fine for grading).
- Citation popovers or click-through to source chunks (would be a nice-to-have for `NOTES.md`).
- Non-Wikipedia sources (PDFs, arbitrary URLs).
- Production observability — metrics, distributed tracing, log aggregation.
- Visual polish beyond a clean, single-column HTMX page.
- Horizontal scaling, queueing, background workers.
- A CI pipeline. Coverage is generated locally and committed.

---

## 6. Assumptions

- **A-1** Reviewer's machine can run a 3B-parameter quantised model in Ollama. The brief explicitly endorses this size.
- **A-2** Reviewer has Docker Desktop (or equivalent) with at least 8 GB RAM available to the daemon. Documented in the README.
- **A-3** Wikipedia's HTML structure is stable enough for a CSS-selector based scraper. If it changes, this is a maintenance problem, not a design flaw.
- **A-4** Articles fit comfortably in the embedding model's context window after chunking. Extremely long articles (e.g. "World War II") may be truncated to a configurable maximum number of chunks; this is logged and surfaced.
- **A-5** Single-user, single-article, single-process is the target. No concurrency requirements beyond what FastAPI gives for free.

---

## 7. Unilateral decisions

Where the brief left choices open, this is what I picked and why.

| Decision | Choice | Reasoning |
|---|---|---|
| Backend | **FastAPI** | Async-friendly, lightweight, pairs naturally with HTMX. Strong test ergonomics via `httpx` + `pytest`. |
| Frontend | **HTMX + Jinja2 templates served by FastAPI** | One container instead of two. Zero JS build pipeline. The brief explicitly says aesthetics are not graded. |
| LLM runtime | **Ollama** (`llama3.2:3b`) | Brief suggests it; 3B size runs on a laptop; HTTP API is trivial to mock. |
| Embeddings | **`nomic-embed-text` via Ollama** | Keeps the entire model surface inside one runtime. One container to manage, one client to mock. 768-dim, good general-purpose quality. |
| Vector DB | **Qdrant** | First-class Docker image, simple HTTP API, supports metadata filtering (needed for per-article isolation), no Python-only quirks. |
| Chunking | **Section-aware, ~512 tokens, ~64 overlap** | Wikipedia is naturally sectioned. Splitting on section boundaries preserves coherent context far better than naive fixed-size sliding windows. |
| Top-K | **K = 5** | Empirical default; tunable via env. Enough context for multi-fact questions, small enough to keep the prompt under the LLM's window. |
| Re-ingest behaviour | **Replace existing vectors for the article** | Avoids stale duplicates if the user re-pastes the same URL after editing chunking config. |
| UI for chat history | **In-page DOM only, no persistence** | Out-of-scope to store conversations; the brief explicitly forbids history. |
| Coverage exclusions | **`main.py` entrypoint, `templates/`, generated migrations if any** | The brief allows excluding "generated boilerplate, framework glue, and the entrypoint file". |

---

## 8. Open questions (decided unilaterally)

These were genuine ambiguities. I picked an answer and noted it so a reviewer can disagree explicitly.

- **Q-1 — Should the chat answer cite which chunks it used?** *Decided: no, not in v1.* Adding citations adds prompt complexity and a second LLM hop or output parser. Listed in `NOTES.md` as a 2-day extension. The grounding constraint is enforced via system prompt and low-score refusal, not via citations.
- **Q-2 — Should the summary be re-generated on every page load?** *Decided: no.* It is generated once at ingest time and cached alongside the article record (in Qdrant payload or a small SQLite table — see `DESIGN.md`). Re-generating per request would waste tokens and slow the UX.
- **Q-3 — How to handle very long articles?** *Decided: hard cap at N chunks (default 200) after section-aware splitting.* Surface a banner if truncation occurred. Better than a 10-minute embedding pass on first load.
- **Q-4 — Should we stream chat responses?** *Decided: no for v1.* Streaming via Server-Sent Events with HTMX is doable but adds complexity to both backend and tests. A single-response chat is enough to demonstrate the RAG loop. Noted in `NOTES.md`.
- **Q-5 — Should embeddings be precomputed in tests?** *Decided: yes — fixtures contain deterministic stub vectors.* The `EmbeddingClient` is fully mocked in unit tests; only the integration test hits real embeddings.
- **Q-6 — Containerise Ollama or rely on host-side install?** *Decided: containerise.* Truer to "single-command bring-up". A first-boot service pulls the model. Documented as the trade-off in `DESIGN.md`.

---

## 9. Acceptance checklist

The submission is complete when:

- [ ] `REQUIREMENTS.md`, `DESIGN.md`, `TASKS.md`, `README.md`, `NOTES.md` exist at the repo root.
- [ ] `docker compose up` brings the full stack online with no manual steps beyond copying `.env.example` to `.env`.
- [ ] End-to-end flow works from a fresh clone on a machine with Docker only.
- [ ] Test suite passes; line coverage report ≥ 85% on non-excluded code.
- [ ] Integration test against the real wired stack passes.
- [ ] Coverage report (HTML or screenshot) committed.
- [ ] Short screen recording or screenshots committed.
- [ ] No secrets or API keys committed; `.env.example` is the only configuration template.
- [ ] `TASKS.md` reflects what was actually done, not the original plan.
