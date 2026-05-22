"""End-to-end integration test against a real wired stack.

This test is skipped unless `RUN_INTEGRATION=1` is set in the environment, because it
requires a live Ollama service (with the configured LLM and embedding models pulled)
and a live Qdrant service.

Typical local run after `docker compose up -d qdrant ollama` and pulling the models:

    RUN_INTEGRATION=1 \\
    OLLAMA_BASE_URL=http://localhost:11434 \\
    QDRANT_URL=http://localhost:6333 \\
    META_DB_PATH=/tmp/wiki-rag-int.sqlite \\
    pytest -m integration

The test:
  1. Serves a known Wikipedia-style HTML article from a local HTTP fixture.
  2. Calls the real IngestService (real Ollama + real Qdrant).
  3. Calls the real RAGService with a question whose answer is in a known chunk.
  4. Asserts the model produced a grounded answer mentioning a known fact.

It is the single test that proves the wiring; everything else uses fakes.
"""

from __future__ import annotations

import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

_RUN = os.environ.get("RUN_INTEGRATION") == "1"

if not _RUN:
    pytest.skip("integration tests are opt-in; set RUN_INTEGRATION=1", allow_module_level=True)


FIXTURE_HTML = (
    Path(__file__).parent.parent / "fixtures" / "wiki" / "sample_article.html"
).read_text(encoding="utf-8")


class _FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(FIXTURE_HTML.encode("utf-8"))

    def log_message(self, *_args, **_kwargs):
        pass


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def fixture_server():
    port = _free_port()
    server = HTTPServer(("127.0.0.1", port), _FixtureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/wiki/Example_Topic"
    finally:
        server.shutdown()
        server.server_close()


def test_real_stack_ingest_and_chat(fixture_server, monkeypatch):
    # Point the scraper's URL validator at a local server by monkey-patching
    # the host check. We are testing wiring, not URL validation.
    from app.clients import wikipedia_scraper as ws

    monkeypatch.setattr(ws, "_is_wikipedia_url", lambda _u: True)

    from app.dependencies import get_ingest_service, get_rag_service

    ingest = get_ingest_service()
    rag = get_rag_service()

    result = ingest.ingest(fixture_server)
    assert result.chunk_count > 0
    assert len(result.summary) > 50

    chat = rag.answer(article_id=result.article_id, question="What is Example Topic used for?")
    assert chat.grounded is True
    text = chat.answer.lower()
    assert any(
        word in text for word in ("engineering", "medicine", "social", "application")
    ), f"expected a grounded application answer, got: {chat.answer!r}"
