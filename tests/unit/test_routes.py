from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app.dependencies import get_ingest_service, get_rag_service
from app.exceptions import InvalidUrlError
from app.main import create_app
from app.services.ingest_service import IngestResult
from app.services.rag_service import REFUSAL, ChatResult


@dataclass
class _IngestStub:
    result: IngestResult | None = None
    exc: Exception | None = None

    def ingest(self, url: str, **_kwargs) -> IngestResult:
        if self.exc is not None:
            raise self.exc
        assert self.result is not None
        return self.result


@dataclass
class _RAGStub:
    result: ChatResult | None = None
    exc: Exception | None = None

    def answer(self, article_id: str, question: str) -> ChatResult:
        if self.exc is not None:
            raise self.exc
        assert self.result is not None
        return self.result


@pytest.fixture
def app_factory():
    def _factory(ingest_stub: _IngestStub | None = None, rag_stub: _RAGStub | None = None):
        app = create_app()
        if ingest_stub is not None:
            app.dependency_overrides[get_ingest_service] = lambda: ingest_stub
        if rag_stub is not None:
            app.dependency_overrides[get_rag_service] = lambda: rag_stub
        return app

    return _factory


@pytest.fixture
def client(app_factory) -> Iterator[TestClient]:
    yield from _make_client(app_factory)


def _make_client(app_factory):
    app = app_factory()
    with TestClient(app) as c:
        yield c


def test_index_renders():
    app = create_app()
    with TestClient(app) as c:
        resp = c.get("/")
    assert resp.status_code == 200
    assert "Wiki RAG Chat" in resp.text
    assert "/ingest" in resp.text


def _make_result(**kwargs) -> IngestResult:
    defaults = dict(
        article_id="abc",
        title="My Title",
        summary="Concise summary.",
        source_url="https://en.wikipedia.org/wiki/X",
        chunk_count=12,
        truncated=False,
    )
    defaults.update(kwargs)
    return IngestResult(**defaults)


def test_ingest_start_returns_progress_panel(app_factory):
    """POST /ingest always returns 200 with the polling progress panel."""
    stub = _IngestStub(result=_make_result())
    app = app_factory(ingest_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/ingest", data={"url": "https://en.wikipedia.org/wiki/X"})
    assert resp.status_code == 200
    assert "ingest-progress" in resp.text
    assert "/ingest/status/" in resp.text


def test_ingest_status_unknown_job(app_factory):
    """GET /ingest/status/{id} for an unknown job returns session-expired message."""
    app = app_factory()
    with TestClient(app) as c:
        resp = c.get("/ingest/status/nonexistent000")
    assert resp.status_code == 200
    assert "expired" in resp.text.lower() or "restart" in resp.text.lower()


def test_ingest_status_in_progress(app_factory):
    """GET for an in-progress job shows completed steps and the current step."""
    from app.routes import ingest as ingest_mod
    from app.routes.ingest import _Job

    job_id = "testjobinprog"
    with ingest_mod._lock:
        ingest_mod._jobs[job_id] = _Job(
            steps_done=["Scraping article\u2026"], current="Chunking text\u2026"
        )
    try:
        app = app_factory()
        with TestClient(app) as c:
            resp = c.get(f"/ingest/status/{job_id}")
        assert resp.status_code == 200
        assert "Scraping article" in resp.text
        assert "Chunking text" in resp.text
    finally:
        with ingest_mod._lock:
            ingest_mod._jobs.pop(job_id, None)


def test_ingest_status_done_returns_summary(app_factory):
    """GET for a completed job returns the summary panel with title and summary."""
    from app.routes import ingest as ingest_mod
    from app.routes.ingest import _Job

    job_id = "testjobdone00"
    with ingest_mod._lock:
        ingest_mod._jobs[job_id] = _Job(done=True, result=_make_result())
    try:
        app = app_factory()
        with TestClient(app) as c:
            resp = c.get(f"/ingest/status/{job_id}")
        assert resp.status_code == 200
        assert "My Title" in resp.text
        assert "Concise summary." in resp.text
    finally:
        with ingest_mod._lock:
            ingest_mod._jobs.pop(job_id, None)


def test_ingest_status_done_truncated_shows_badge(app_factory):
    """Completed job with truncated=True surfaces the truncation badge."""
    from app.routes import ingest as ingest_mod
    from app.routes.ingest import _Job

    job_id = "testjobtrunc0"
    with ingest_mod._lock:
        ingest_mod._jobs[job_id] = _Job(done=True, result=_make_result(truncated=True, chunk_count=200))
    try:
        app = app_factory()
        with TestClient(app) as c:
            resp = c.get(f"/ingest/status/{job_id}")
        assert "truncated" in resp.text.lower()
    finally:
        with ingest_mod._lock:
            ingest_mod._jobs.pop(job_id, None)


def test_ingest_status_error_shows_message(app_factory):
    """GET for a failed job surfaces the error message."""
    from app.routes import ingest as ingest_mod
    from app.routes.ingest import _Job

    job_id = "testjoberror0"
    with ingest_mod._lock:
        ingest_mod._jobs[job_id] = _Job(done=True, error="URL must be a Wikipedia article.")
    app = app_factory()
    with TestClient(app) as c:
        resp = c.get(f"/ingest/status/{job_id}")
    assert resp.status_code == 200
    assert "Wikipedia article" in resp.text


def test_ingest_missing_url_returns_422(app_factory):
    stub = _IngestStub(result=_make_result())
    app = app_factory(ingest_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/ingest", data={})
    assert resp.status_code == 422


def test_ingest_thread_happy_path(app_factory):
    """Full thread smoke-test: POST then poll status until summary appears."""
    import re
    import time

    stub = _IngestStub(result=_make_result())
    app = app_factory(ingest_stub=stub)
    with TestClient(app) as c:
        start_resp = c.post("/ingest", data={"url": "https://en.wikipedia.org/wiki/X"})
    assert start_resp.status_code == 200
    match = re.search(r"/ingest/status/([a-f0-9]+)", start_resp.text)
    assert match, "job_id URL not found in response"
    job_id = match.group(1)
    with TestClient(app) as c:
        for _ in range(20):
            status_resp = c.get(f"/ingest/status/{job_id}")
            if "My Title" in status_resp.text:
                break
            time.sleep(0.05)
    assert "My Title" in status_resp.text


def test_ingest_thread_error_path(app_factory):
    """Full thread smoke-test: stub raises InvalidUrlError; status shows error."""
    import re
    import time

    stub = _IngestStub(exc=InvalidUrlError())
    app = app_factory(ingest_stub=stub)
    with TestClient(app) as c:
        start_resp = c.post("/ingest", data={"url": "https://example.com"})
    assert start_resp.status_code == 200
    match = re.search(r"/ingest/status/([a-f0-9]+)", start_resp.text)
    assert match
    job_id = match.group(1)
    with TestClient(app) as c:
        for _ in range(20):
            status_resp = c.get(f"/ingest/status/{job_id}")
            if "Wikipedia article" in status_resp.text:
                break
            time.sleep(0.05)
    assert "Wikipedia article" in status_resp.text


def test_chat_happy_path(app_factory):
    stub = _RAGStub(
        result=ChatResult(answer="A grounded answer.", grounded=True, used_chunk_ids=("abc:0000",))
    )
    app = app_factory(rag_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/chat", data={"article_id": "abc", "question": "what?"})
    assert resp.status_code == 200
    assert "A grounded answer." in resp.text
    assert "what?" in resp.text
    assert "refused" not in resp.text


def test_chat_refusal_renders_refused_class(app_factory):
    stub = _RAGStub(result=ChatResult(answer=REFUSAL, grounded=False, used_chunk_ids=()))
    app = app_factory(rag_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/chat", data={"article_id": "abc", "question": "random?"})
    assert resp.status_code == 200
    assert REFUSAL in resp.text
    assert "refused" in resp.text


def test_chat_service_error_renders_error(app_factory):
    from app.exceptions import LLMUnavailableError

    stub = _RAGStub(exc=LLMUnavailableError("down"))
    app = app_factory(rag_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/chat", data={"article_id": "abc", "question": "q?"})
    assert resp.status_code == 503
    assert "LLM" in resp.text or "reachable" in resp.text.lower()


def test_chat_missing_form_fields_422(app_factory):
    stub = _RAGStub(result=ChatResult(answer="x", grounded=True, used_chunk_ids=()))
    app = app_factory(rag_stub=stub)
    with TestClient(app) as c:
        resp = c.post("/chat", data={"article_id": "abc"})
    assert resp.status_code == 422
