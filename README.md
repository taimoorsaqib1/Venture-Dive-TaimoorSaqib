# Wiki RAG Chat

A small containerised web application that ingests a Wikipedia article and lets you chat with its contents. Summarisation and Q&A run against a **local LLM** via Ollama. Answers are grounded in retrieved chunks of the article (RAG), not the model's general knowledge.

Built for the VentureDive Engineering Take-Home Test. The planning artefacts (`REQUIREMENTS.md`, `DESIGN.md`, `TASKS.md`) are the primary record of how this was built; this README is the operating manual.

---

## Prerequisites

- **Docker Desktop** (or compatible engine) with **≥ 8 GB RAM** allocated to the daemon
- ~3 GB free disk for model weights (`llama3.2:1b` + `nomic-embed-text`)
- A network connection on first boot (to pull the models — they are cached afterwards in a Docker volume)

That is it. You do **not** need Python locally to run the app.

---

## Quick start

```bash
cp .env.example .env
docker compose up
```

The first boot will:
1. Start Qdrant and Ollama containers.
2. Run a one-shot `ollama-pull` container that downloads `llama3.2:1b` (~1.3 GB) and `nomic-embed-text` (~275 MB). **This takes a few minutes** the first time and zero seconds afterwards.
3. Start the FastAPI app once both models are pulled.

When you see `Uvicorn running on http://0.0.0.0:8000`, open <http://localhost:8000>.

Paste any Wikipedia article URL into the form (e.g. `https://en.wikipedia.org/wiki/Albert_Einstein`), wait for the summary, then ask questions.

---

## How it works (the 60-second tour)

```
URL → scrape → chunk → embed → Qdrant
                ↓
              summarise (LLM) → shown above chat box
                ↓
question → embed → top-K retrieve → prompt LLM with context only → grounded answer
```

The LLM is instructed to answer **only from the retrieved context** and to refuse with a fixed string if the answer is not present. There is also a similarity-score floor below which the app refuses without calling the LLM.

See `DESIGN.md` for the full architecture, component contracts, prompt design, and trade-offs.

---

## Configuration

All knobs live in `.env`. Copy `.env.example` and adjust. The defaults are sensible.

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_LLM_MODEL` | `llama3.2:1b` | Chat / summary model |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embeddings (768-dim) |
| `CHUNK_SIZE_TOKENS` | `512` | Target chunk size |
| `CHUNK_OVERLAP_TOKENS` | `64` | Overlap between chunks |
| `MAX_CHUNKS_PER_ARTICLE` | `200` | Truncation cap |
| `TOP_K` | `5` | Retrieval depth |
| `SCORE_THRESHOLD` | `0.25` | Below this, app refuses without calling the LLM |

---

## Running tests

The unit suite is fast and self-contained (LLM + Qdrant are mocked). It is what enforces the 85 % coverage gate.

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest --cov=app --cov-report=term-missing --cov-report=html
```

On Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\pytest --cov=app --cov-report=term-missing --cov-report=html
```

The HTML report lands in `htmlcov/`. A snapshot is committed under `coverage/` for the reviewer.

### Integration test (opt-in)

There is one end-to-end test that boots a local HTTP server with a known article and exercises the **real wired stack** (real Ollama, real Qdrant). It is skipped by default. To run it:

```bash
# 1. bring up the dependencies (not the app)
docker compose up -d qdrant ollama
docker compose up ollama-pull  # one-shot; waits for model pull

# 2. run the test against host-mapped ports
RUN_INTEGRATION=1 \
  OLLAMA_BASE_URL=http://localhost:11434 \
  QDRANT_URL=http://localhost:6333 \
  META_DB_PATH=$(pwd)/data/meta.sqlite \
  pytest -m integration -v
```

---

## Troubleshooting

**"Local LLM is not reachable"** — Ollama is still starting up or the model has not finished pulling. Watch `docker compose logs -f ollama-pull`. First boot is the slow one.

**"Embedding model is not loaded"** — Same root cause as above. Wait for `ollama-pull` to exit successfully.

**The summary takes 30+ seconds** — Expected on a laptop CPU with a 3B model. The chat is faster because the prompt is shorter. Larger laptops or GPU acceleration will help, but the brief explicitly endorses small models.

**Docker reports OOM** — Bump Docker Desktop's memory allocation to 8 GB or run a smaller model (`phi3:mini`) by editing `.env`.

**App container exits before Ollama is ready** — `depends_on` waits for `ollama-pull` to complete, which itself waits for Ollama health. If you have edited the compose file, double-check the dependency chain.

---

## Known limitations

These are deliberate — see `REQUIREMENTS.md` §5 (Out of scope) and §8 (Open questions decided unilaterally):

- One article at a time. Re-ingesting the same URL replaces existing chunks.
- No conversation memory — each question is answered independently against the article.
- No streaming responses. Each `/chat` call returns one full answer.
- No citation chips on chat answers. Grounding is enforced via the system prompt + score-threshold refusal.
- Very long articles are capped at 200 chunks (a banner indicates truncation).

The `NOTES.md` file lists what would change with another two days.

---

## Project layout

```
.
├── REQUIREMENTS.md     # what we are building
├── DESIGN.md           # how it is put together
├── TASKS.md            # execution log
├── NOTES.md            # what I would change with more time
├── docker-compose.yml  # app + qdrant + ollama + ollama-pull
├── Dockerfile          # multi-stage build for the app
├── .env.example        # every configurable variable
├── pyproject.toml      # deps + coverage config
├── app/
│   ├── clients/        # Wikipedia scraper, Ollama LLM/embed, Qdrant store
│   ├── services/       # Chunker, IngestService, RAGService, ArticleMetaStore
│   ├── routes/         # FastAPI routes
│   └── templates/      # HTMX/Jinja templates
└── tests/
    ├── unit/           # fast, fully mocked
    └── integration/    # opt-in, real stack
```
