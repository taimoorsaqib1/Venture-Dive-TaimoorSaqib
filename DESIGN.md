# Design

How the app is put together and why. This document is the architectural source of truth: components, contracts, data flow, and the trade-offs behind each choice. If `REQUIREMENTS.md` says *what*, this says *how*.

---

## 1. Architecture at a glance

```
┌──────────────────────────────────────────────────────────────────────┐
│                            Browser                                    │
│   HTMX page  ── URL form ──▶ /ingest                                  │
│                ◀── summary + chat panel HTML partial                  │
│                ── question ──▶ /chat                                  │
│                ◀── grounded answer partial                            │
└──────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    FastAPI app  (container: app)                      │
│                                                                       │
│   routes/                  services/                                  │
│   ├─ ingest.py     ───▶    ├─ ingest_service.py                       │
│   ├─ chat.py       ───▶    │   ├─ WikipediaScraper                    │
│   └─ index.py              │   ├─ Chunker                             │
│                            │   ├─ EmbeddingClient ──┐                 │
│                            │   ├─ VectorStore ─────┐│                 │
│                            │   └─ LLMClient ──────┐││                 │
│                            └─ rag_service.py      │││                 │
│                                ├─ retrieve         │││                 │
│                                └─ answer (LLM)     │││                 │
│                                                    │││                 │
└────────────────────────────────────────────────────┼┼┼─────────────────┘
                                                    │││
              ┌─────────────────────────────────────┘││
              │                ┌─────────────────────┘│
              │                │                ┌─────┘
              ▼                ▼                ▼
        ┌──────────┐     ┌──────────┐     ┌─────────────┐
        │  Ollama  │     │  Qdrant  │     │   Ollama    │
        │ embed    │     │ vectors  │     │ chat/       │
        │ model    │     │ + meta   │     │ summarise   │
        └──────────┘     └──────────┘     └─────────────┘
        (container)      (container)      (container)
        nomic-embed-text                   llama3.2:1b
```

Three containers in the compose stack: `app`, `qdrant`, `ollama`. A short-lived `ollama-pull` init service pulls the model on first boot and exits.

---

## 2. Data flow

### 2.1 Ingest path  (`POST /ingest`, form-encoded `url`)

```
URL  ──▶ validate (host = *.wikipedia.org)
      ──▶ WikipediaScraper.fetch(url)        → Article{title, sections, source_url}
      ──▶ Chunker.split(article)             → list[Chunk{text, section, idx}]
      ──▶ EmbeddingClient.embed_batch(texts) → list[vector]
      ──▶ VectorStore.upsert(article_id, chunks, vectors)
      ──▶ LLMClient.summarise(article.full_text) → summary str
      ──▶ ArticleMetaStore.save(article_id, summary, source_url)
      ──▶ return HTML partial: summary panel + empty chat box
```

The article ID is `sha1(canonical_url)[:16]` — deterministic, so re-pasting the same URL replaces existing chunks via Qdrant's upsert-by-ID semantics.

### 2.2 Chat path  (`POST /chat`, form-encoded `article_id`, `question`)

```
question ──▶ EmbeddingClient.embed_query(question)  → q_vector
          ──▶ VectorStore.search(article_id, q_vector, k=5) → list[Chunk]
          ──▶ build prompt:
                  system: "Answer only from the provided context.
                           If the answer is not present, say so."
                  context: <chunk_1>\n\n<chunk_2>\n\n...
                  user: <question>
          ──▶ LLMClient.chat(prompt) → answer str
          ──▶ return HTML partial: question + answer rows
```

Low-score guard: if the best retrieval score is below a configurable threshold (default 0.25 cosine), the app short-circuits and returns "I could not find an answer to that in the article" without calling the LLM. Saves tokens and reinforces grounding.

---

## 3. Components and contracts

Each component is a small Python module behind a `typing.Protocol`. Tests substitute fakes; nothing in the business logic depends on a concrete library.

### 3.1 `WikipediaScraper`

```python
class WikipediaScraper(Protocol):
    def fetch(self, url: str) -> Article: ...

@dataclass(frozen=True)
class Article:
    article_id: str        # sha1(canonical_url)[:16]
    source_url: str
    title: str
    sections: list[Section]
    full_text: str         # concatenated, used for summarisation

@dataclass(frozen=True)
class Section:
    heading: str           # "" for the lede
    text: str
```

Implementation uses `requests` + `beautifulsoup4`. Selectors target `#mw-content-text > .mw-parser-output` and strip `.reference`, `.navbox`, `.infobox`, `.hatnote`, `#References`, `#External_links`, `#See_also`. Disambiguation pages (detected via the `.disambig` CSS class) raise `EmptyArticleError`.

### 3.2 `Chunker`

```python
class Chunker(Protocol):
    def split(self, article: Article) -> list[Chunk]: ...

@dataclass(frozen=True)
class Chunk:
    article_id: str
    chunk_id: str          # f"{article_id}:{idx:04d}"
    text: str
    section: str
    idx: int
```

Strategy: section-aware sliding window.
- Walk sections in order. If a section fits in `chunk_size` tokens, it becomes one chunk.
- Otherwise split it on paragraph boundaries with a 64-token overlap between adjacent chunks of the same section.
- Token counting uses `tiktoken` with the `cl100k_base` encoding as a portable proxy — we are not feeding GPT, but it is a stable, fast tokenizer that approximates Llama's token count closely enough for sizing.
- Hard cap of `MAX_CHUNKS` (default 200) per article. Truncation is logged and surfaced as a banner in the UI.

### 3.3 `EmbeddingClient`

```python
class EmbeddingClient(Protocol):
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...
```

Concrete: `OllamaEmbeddingClient` hitting `POST /api/embeddings` with `model=nomic-embed-text`. 768-dim output. Batches are issued sequentially — Ollama's embedding endpoint is single-input per call; batching is in the client, not the server.

### 3.4 `VectorStore`

```python
class VectorStore(Protocol):
    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None: ...
    def search(self, article_id: str, query_vector: list[float], k: int) -> list[ScoredChunk]: ...
    def delete_article(self, article_id: str) -> None: ...

@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float
```

Concrete: `QdrantVectorStore` using a single collection `wiki_chunks`. Each point's payload contains `article_id`, `chunk_id`, `text`, `section`, `idx`, `source_url`. Per-article isolation is enforced via a Qdrant filter on `article_id` at query time, not by separate collections — keeps the schema simple and avoids collection-management overhead.

### 3.5 `LLMClient`

```python
class LLMClient(Protocol):
    def summarise(self, text: str) -> str: ...
    def chat(self, system: str, context: str, question: str) -> str: ...
```

Concrete: `OllamaLLMClient` hitting `POST /api/chat` with `model=llama3.2:1b`. Temperature 0.2 for both calls — we want grounded, low-variance output.

### 3.6 `ArticleMetaStore`

Tiny key-value store for `article_id → (source_url, title, summary, ingested_at, truncated: bool)`. Backed by SQLite in a mounted volume. Avoids putting the summary inside Qdrant payloads (which would duplicate it across every chunk).

### 3.7 `IngestService` and `RAGService`

Thin orchestrators. No I/O of their own; they compose the clients above. This is the line at which unit tests stop and integration tests begin.

---

## 4. Prompt design

### 4.1 Summarisation prompt

```
You are an editor producing a neutral, factual summary of a Wikipedia
article. Write 150-250 words. Cover the article's main subject, key
facts, and notable sections. Do not introduce information that is not
in the article. Do not include a preamble.

ARTICLE:
<full text>
```

If `full_text` exceeds the LLM's context window, the text is truncated by section in reverse order of length until it fits — this keeps the lede and early sections, which carry the article's main thrust.

### 4.2 Chat prompt

```
SYSTEM:
You answer questions strictly from the CONTEXT below, which is drawn
from a single Wikipedia article. If the answer is not contained in
the CONTEXT, reply exactly: "I could not find an answer to that in
the article." Do not use general knowledge. Do not speculate.

CONTEXT:
[Section: <heading>] <chunk text>
---
[Section: <heading>] <chunk text>
...

USER:
<question>
```

The exact refusal string is asserted in tests — it is the contract that "grounded" means something concrete.

---

## 5. Why these choices

| Choice | Alternatives considered | Why we picked it |
|---|---|---|
| **FastAPI + HTMX** | Next.js + FastAPI, Django + HTMX, Streamlit | One container, no JS build, server-rendered partials are trivially testable. Streamlit would have been faster but is awkward to test and containerise cleanly. |
| **Ollama** for LLM and embeddings | vLLM, llama.cpp-python in-process | Ollama's HTTP API is dead simple to mock, runs anywhere, and keeps one runtime for both LLM and embeddings — fewer moving parts, fewer model files. vLLM has better throughput but needs a GPU and is heavier to containerise. |
| **`llama3.2:1b`** | `llama3.2:3b`, `qwen2.5:3b`, `phi3:mini` | Smallest Llama 3.2 variant; fits comfortably on a laptop CPU with <2 GB RAM. Reliable for short-form grounded output. Upgrade to `3b` for noticeably better quality if resources allow. |
| **`nomic-embed-text`** | `bge-small`, OpenAI `text-embedding-3-small`, sentence-transformers in-process | Runs under Ollama (same container as the LLM), no extra runtime. Hosted embeddings are explicitly allowed by the brief but would add a network dep with no real upside. In-process `sentence-transformers` would bloat the app image with PyTorch. |
| **Qdrant** | Chroma, pgvector, FAISS, Weaviate | Cleanest Docker image, simple HTTP API, mature metadata filtering. Chroma is also fine; Qdrant just has the most predictable behaviour on restart. FAISS is in-process — the brief calls that out as "toy" unless justified, and we don't have a justification. |
| **HTMX partials, no SPA** | React, Svelte | Brief says aesthetics are not graded. HTMX keeps the app to a single Python process. Easier to test (server-rendered HTML is just a string). |
| **SQLite for article metadata** | Postgres, Qdrant payload duplication | Article meta is tiny and single-user. Postgres would be a third container for ~5 KB of data. Duplicating summary across every chunk payload is wasteful. |
| **Section-aware chunking** | Naive 512-token sliding window | Wikipedia sections carry semantic boundaries. Splitting across them mixes topics in one chunk and degrades retrieval. The extra complexity is small. |
| **Top-K = 5** | K=3, K=10 | 3 misses on multi-fact questions; 10 dilutes the prompt with marginal chunks and risks blowing past Llama 3.2:3b's effective context. 5 is the empirical middle. Tunable via env. |
| **Score threshold refusal** | Always pass through to LLM | The brief says answers must be grounded. A threshold guard is a cheap, deterministic mechanism that supplements the system prompt. |
| **Re-ingest replaces, not appends** | Append + dedupe later | Idempotent ingestion is the simplest correct behaviour. Avoids stale chunks if the user adjusts chunking config and re-runs. |

---

## 6. Configuration

All tunables live in `.env`. `.env.example` is committed; `.env` is gitignored.

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Ollama HTTP endpoint |
| `OLLAMA_LLM_MODEL` | `llama3.2:1b` | Chat / summarisation model |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model |
| `QDRANT_URL` | `http://qdrant:6333` | Qdrant HTTP endpoint |
| `QDRANT_COLLECTION` | `wiki_chunks` | Collection name |
| `CHUNK_SIZE_TOKENS` | `512` | Target chunk size |
| `CHUNK_OVERLAP_TOKENS` | `64` | Overlap between adjacent chunks |
| `MAX_CHUNKS_PER_ARTICLE` | `200` | Hard cap; triggers truncation banner |
| `TOP_K` | `5` | Retrieval depth |
| `SCORE_THRESHOLD` | `0.25` | Cosine score below which we refuse |
| `META_DB_PATH` | `/data/meta.sqlite` | SQLite path inside the app container |

---

## 7. Failure modes and how the app responds

| Failure | Detection | User-facing response |
|---|---|---|
| URL not a Wikipedia host | `urlparse` check in the route | 400 with "URL must be a Wikipedia article" |
| Wikipedia 404 / network failure | `requests.HTTPError` / `ConnectionError` | 502 with "Could not fetch that article" |
| Empty article body | `len(full_text) < 200` after scrape | 422 with "Article is empty or a disambiguation page" |
| Disambiguation page | `.disambig` selector present | Same as empty article |
| Ollama unreachable | `httpx.ConnectError` from client | 503 with "Local LLM is not reachable" |
| Qdrant unreachable | `httpx.ConnectError` from client | 503 with "Vector store is not reachable" |
| Embedding returns 0-vectors | sanity check on first batch | 502 with "Embedding model is not loaded" — usually means first-boot pull is still in progress |
| Retrieval scores all below threshold | check in `RAGService` | Deterministic refusal string (no LLM call) |
| LLM produces empty response | output sanity check | 502 with retry hint |

Each surfaced error has a corresponding unit test.

---

## 8. Testing strategy

- **Unit tests** mock `EmbeddingClient`, `VectorStore`, and `LLMClient` with hand-rolled fakes (no `unittest.mock` magic) so behaviour is explicit and refactor-safe.
  - `WikipediaScraper` is tested against committed HTML fixtures.
  - `Chunker` is tested for size/overlap invariants and section boundary preservation.
  - `RAGService` is tested for: top-K selection, score threshold refusal, prompt assembly, refusal string contract.
  - Route handlers are tested with `httpx.AsyncClient` against the FastAPI app, services injected as fakes via dependency overrides.
- **Integration test** (one, marked `@pytest.mark.integration`) spins up the real compose stack (or uses testcontainers for Qdrant + a small Ollama model), ingests a known small fixture article served from a local HTTP fixture (not the live Wikipedia), and asks a question whose answer is in a known chunk. Asserts the answer contains expected tokens. This is the test that proves the wiring.
- **Coverage**: `pytest --cov=app --cov-report=html --cov-report=term-missing`. Exclusions configured in `pyproject.toml`: `app/main.py`, `app/templates/`. The HTML report is committed under `coverage/`.

---

## 9. Containerisation

`docker-compose.yml` defines:

- `qdrant` — official `qdrant/qdrant:latest`, persistent volume `qdrant_data`.
- `ollama` — official `ollama/ollama:latest`, persistent volume `ollama_data` (model weights survive restarts).
- `ollama-pull` — one-shot container that runs `ollama pull llama3.2:1b && ollama pull nomic-embed-text` against the `ollama` service, then exits. The `app` service `depends_on` it via `condition: service_completed_successfully`.
- `app` — multi-stage build from `python:3.12-slim`. Final image installs only runtime deps; build deps and tests are dropped. Exposes port 8000. `depends_on` qdrant (healthy) and ollama-pull (completed).

Healthchecks: Qdrant has a `/healthz` endpoint; the compose healthcheck uses it. Ollama is checked via `GET /api/tags`.

---

## 10. AI-agent workflow notes

This project is being built with Claude Code as the primary IDE agent.

- **Planning**: this `DESIGN.md`, the companion `REQUIREMENTS.md`, and `TASKS.md` were drafted in conversation with the agent. The agent proposed the initial scaffold; trade-offs were negotiated explicitly (e.g. HTMX vs React, Qdrant vs Chroma, containerised vs host-side Ollama). All unilateral decisions are recorded in `REQUIREMENTS.md` §7-8.
- **Execution**: tasks in `TASKS.md` are small enough that a single agent run can complete one end-to-end (implementation + unit tests). Commits are per-task.
- **Hosted models during development**: the IDE agent may use hosted models (Claude). The **running application** uses only the local Ollama models per `NFR-1`.
- **Anything I corrected or rewrote by hand** will be noted in `NOTES.md` at submission time.

---

## 11. What this design deliberately does not do

- No streaming. Single-response chat. Simpler, easier to test, easier to grade.
- No citations / chunk attribution UI. Listed for `NOTES.md` as the natural next extension.
- No retry / backoff on Ollama or Qdrant. First failure surfaces to the user with a clear error; the brief favours honesty over polish.
- No background ingestion. `POST /ingest` is synchronous. For a 5-section article this is acceptable; for "World War II" it will take a minute. The truncation cap keeps the worst case bounded.
- No rate limiting, no CSRF, no CSP. Single-user local app.
