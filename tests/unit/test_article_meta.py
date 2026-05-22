from __future__ import annotations

import pytest

from app.models import ArticleMeta
from app.services.article_meta import ArticleMetaStore


@pytest.fixture
def store() -> ArticleMetaStore:
    s = ArticleMetaStore(":memory:")
    yield s
    s.close()


def _meta(article_id: str = "abc", truncated: bool = False) -> ArticleMeta:
    return ArticleMeta(
        article_id=article_id,
        source_url="https://en.wikipedia.org/wiki/X",
        title="X",
        summary="A summary.",
        truncated=truncated,
    )


def test_save_then_get_roundtrip(store: ArticleMetaStore) -> None:
    store.save(_meta())
    out = store.get("abc")
    assert out is not None
    assert out.title == "X"
    assert out.summary == "A summary."
    assert out.truncated is False


def test_get_missing_returns_none(store: ArticleMetaStore) -> None:
    assert store.get("missing") is None


def test_save_upserts(store: ArticleMetaStore) -> None:
    store.save(_meta())
    updated = ArticleMeta(
        article_id="abc",
        source_url="https://en.wikipedia.org/wiki/X",
        title="X2",
        summary="Updated.",
        truncated=True,
    )
    store.save(updated)
    out = store.get("abc")
    assert out is not None
    assert out.title == "X2"
    assert out.summary == "Updated."
    assert out.truncated is True


def test_delete(store: ArticleMetaStore) -> None:
    store.save(_meta())
    store.delete("abc")
    assert store.get("abc") is None


def test_delete_missing_is_safe(store: ArticleMetaStore) -> None:
    store.delete("never-existed")
    assert store.get("never-existed") is None


def test_file_backed_store_creates_parent_dir(tmp_path) -> None:
    db_path = tmp_path / "nested" / "dir" / "meta.sqlite"
    store = ArticleMetaStore(db_path)
    try:
        store.save(_meta())
        out = store.get("abc")
        assert out is not None
    finally:
        store.close()
    assert db_path.exists()
