# Notes

Honest reflections on what was built, what was traded off, and what the agent got wrong.

---

## What I would do with another two days

Roughly in order of expected payoff per hour:

1. **Citation chips on chat answers.** Track which `chunk_id`s the LLM actually relied on (a small structured output prompt, or a second pass that grades context relevance) and render them as clickable badges next to the answer that scroll the source paragraph into view. This is the highest-leverage feature I deliberately cut — it directly reinforces "answers are grounded" in a way the user can verify themselves.

2. **Server-sent streaming for chat.** HTMX has an SSE extension and FastAPI streams cleanly. The current one-shot response is acceptable for a 3B model but the perceived latency is the worst part of the UX. ~3 hours of work plus a streaming test.

3. **Optional reranker.** A small cross-encoder (e.g. `bge-reranker-base` via sentence-transformers or another local model) over the top-20 retrieved chunks would meaningfully improve answer quality on harder questions. Top-K embedding similarity alone is a known weak point for RAG. I would gate this behind an env var so the default stack stays lean.

4. **Conversation memory within a single article.** Right now each `/chat` call is independent. Carrying the previous 2–3 turns into the prompt (with explicit "if the question refers to earlier turns, look there first") unlocks follow-up questions like "what about its critics?" — currently those fail because the question lacks lexical overlap with any chunk.

5. **Better long-article handling.** The hard cap at 200 chunks is honest but blunt. A smarter strategy: chunk everything, embed everything, but lazily index sections on demand. Or fall back to a hierarchical summarisation pass for sections beyond the cap so the chat can still reference them at a high level.

6. **Healthcheck on the app itself + readiness probe** that confirms Ollama can be reached and the embedding model returns a non-empty vector. Currently the only feedback that something is wrong is a user-facing 503.

7. **CI** — even a single GitHub Actions job that runs the unit suite + ruff would have caught a couple of small issues during the build. Out of scope per the brief, but cheap to add.

---

## What the AI agent got wrong (and I had to correct)

I drove this build with Claude Code in interactive mode. A few patterns are worth flagging:

- **Initial Qdrant payload schema was wishful.** The agent's first draft assumed Qdrant point IDs could be arbitrary strings. Qdrant requires either integer or UUID IDs — I changed `_point_uuid` to hash `chunk_id` and parse it as a UUID. Caught it while writing the upsert test (it would have failed at runtime against a real Qdrant).

- **Ollama embedding endpoint confusion.** The agent initially used `/api/embeddings` (singular per-input) which is the legacy API. The newer batch endpoint is `/api/embed` with an array. I switched to the batch endpoint; saves a per-chunk round-trip and the test data is simpler.

- **Over-eager `try/except` in services.** The agent's first draft wrapped every client call in a `try/except` that re-raised a generic error. I removed all of those: typed exceptions from the clients already carry the right semantics, and a generic wrapper just buries the source. The single boundary where errors become user messages is the FastAPI route layer.

- **Chunker had a subtle off-by-one** in the sliding-window terminator that produced a zero-length final chunk when `len(tokens) % step == 0`. I added the explicit empty-window break and a unit test that catches it.

- **HTMX template paths**. The agent initially put templates under `templates/` at the repo root. The Jinja `TemplateResponse` could not find them in the container because `WORKDIR` is `/app` and the COPY only brings in `app/`. Moved templates under `app/templates/` to match the COPY surface — a small thing but the kind of mismatch that only shows up at `docker compose up` time.

- **`.dockerignore` initially included `*.md`** which is fine — *except* it also excluded `README.md`, which I want in the image for `pip install .` to behave nicely when run from inside the container. Added an explicit `!README.md` re-include.

- **Async vs sync drift.** The agent kept reaching for async in places where it bought nothing (SQLite, BeautifulSoup). I held the line on sync everywhere except the FastAPI routes themselves, which are sync handlers running in FastAPI's threadpool. The result is dramatically simpler tests with no `asyncio.run()` boilerplate.

---

## What the AI got right (worth noting)

- The `Protocol`-based abstraction layer and fake-based testing pattern came together quickly and with very little prompting. The agent suggested fakes-over-mocks unprompted, which matches my own preference.
- The section-aware chunker design — including the "drop References / See also" heading filter — was almost entirely the agent's idea. I had been planning a naive sliding window.
- The score-threshold refusal as a deterministic guard supplementing the system prompt was the agent's suggestion. It is the cleanest part of the grounding story.

---

## Honesty about authorship

Every commit message is truthful. The TASKS.md file labels each task as *AI-delegated*, *AI-paired*, or *by hand* using the definitions in that file's footer. The planning markdown files were drafted by the agent based on conversation and then edited by me for tone and to remove a few aspirational claims about features I had not yet decided to build.

The integration test, the Dockerfile, and the docker-compose.yml were largely AI-paired and then verified by hand on the actual machine.
