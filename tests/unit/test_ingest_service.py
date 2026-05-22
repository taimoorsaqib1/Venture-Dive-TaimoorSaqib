from __future__ import annotations

import pytest

from app.exceptions import EmptyArticleError
from app.services.article_meta import ArticleMetaStore
from app.services.chunker import Chunker
from app.services.ingest_service import IngestService
from tests.fakes import (
    FakeEmbeddingClient,
    FakeLLMClient,
    FakeVectorStore,
    FakeWikipediaScraper,
    make_article,
)


@pytest.fixture
def meta_store():
    s = ArticleMetaStore(":memory:")
    yield s
    s.close()


def _service(article=None, scrape_exc=None, llm: FakeLLMClient | None = None, meta=None):
    return IngestService(
        scraper=FakeWikipediaScraper(article=article, exc=scrape_exc),
        chunker=Chunker(chunk_size_tokens=200, overlap_tokens=20),
        embedder=FakeEmbeddingClient(dim=4),
        vector_store=FakeVectorStore(),
        llm=llm or FakeLLMClient(summary="The summary."),
        meta_store=meta,
    )


def test_ingest_happy_path(meta_store):
    article = make_article()
    svc = _service(article=article, meta=meta_store)
    result = svc.ingest("https://en.wikipedia.org/wiki/X")
    assert result.article_id == article.article_id
    assert result.title == article.title
    assert result.summary == "The summary."
    assert result.chunk_count > 0
    persisted = meta_store.get(article.article_id)
    assert persisted is not None
    assert persisted.summary == "The summary."


def test_ingest_calls_clients_in_order(meta_store):
    article = make_article()
    vector_store = FakeVectorStore()
    embedder = FakeEmbeddingClient(dim=4)
    llm = FakeLLMClient(summary="S")
    svc = IngestService(
        scraper=FakeWikipediaScraper(article=article),
        chunker=Chunker(chunk_size_tokens=200, overlap_tokens=20),
        embedder=embedder,
        vector_store=vector_store,
        llm=llm,
        meta_store=meta_store,
    )
    svc.ingest("https://en.wikipedia.org/wiki/X")

    assert vector_store.ensure_called == 1
    assert vector_store.deleted == [article.article_id]
    assert len(vector_store.upserts) == 1
    assert llm.summarise_calls, "LLM summarise should be called"


def test_ingest_scrape_error_propagates(meta_store):
    svc = _service(scrape_exc=EmptyArticleError(), meta=meta_store)
    with pytest.raises(EmptyArticleError):
        svc.ingest("https://en.wikipedia.org/wiki/X")
    assert meta_store.get("abc1234567890def") is None


def test_ingest_truncates_summary_input(meta_store):
    article = make_article()
    llm = FakeLLMClient(summary="S")
    svc = IngestService(
        scraper=FakeWikipediaScraper(article=article),
        chunker=Chunker(chunk_size_tokens=200, overlap_tokens=20),
        embedder=FakeEmbeddingClient(dim=4),
        vector_store=FakeVectorStore(),
        llm=llm,
        meta_store=meta_store,
    )
    svc.ingest("https://en.wikipedia.org/wiki/X")
    assert len(llm.summarise_calls[0]) <= 12000


def test_ingest_replaces_existing_article(meta_store):
    article = make_article()
    vector_store = FakeVectorStore()
    svc = IngestService(
        scraper=FakeWikipediaScraper(article=article),
        chunker=Chunker(chunk_size_tokens=200),
        embedder=FakeEmbeddingClient(dim=4),
        vector_store=vector_store,
        llm=FakeLLMClient(),
        meta_store=meta_store,
    )
    svc.ingest("https://en.wikipedia.org/wiki/X")
    svc.ingest("https://en.wikipedia.org/wiki/X")
    assert vector_store.deleted.count(article.article_id) == 2
