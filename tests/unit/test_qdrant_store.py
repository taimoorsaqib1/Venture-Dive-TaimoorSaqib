from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from qdrant_client.http.exceptions import UnexpectedResponse

from app.clients.qdrant_store import QdrantVectorStore, _point_uuid
from app.exceptions import VectorStoreUnavailableError
from app.models import Chunk


def _chunk(idx: int = 0, article_id: str = "abc") -> Chunk:
    return Chunk(
        article_id=article_id,
        chunk_id=f"{article_id}:{idx:04d}",
        text=f"chunk text {idx}",
        section="Heading",
        idx=idx,
        source_url="https://en.wikipedia.org/wiki/X",
    )


def test_ensure_ready_creates_collection_when_missing():
    client = MagicMock()
    client.collection_exists.return_value = False
    store = QdrantVectorStore(client=client, collection="c", vector_size=4)
    store.ensure_ready()
    client.create_collection.assert_called_once()
    client.create_payload_index.assert_called_once()


def test_ensure_ready_skips_when_collection_exists():
    client = MagicMock()
    client.collection_exists.return_value = True
    store = QdrantVectorStore(client=client, collection="c")
    store.ensure_ready()
    client.create_collection.assert_not_called()


def test_ensure_ready_wraps_qdrant_errors():
    client = MagicMock()
    client.collection_exists.side_effect = UnexpectedResponse(
        status_code=500, reason_phrase="boom", content=b"", headers=None
    )
    store = QdrantVectorStore(client=client, collection="c")
    with pytest.raises(VectorStoreUnavailableError):
        store.ensure_ready()


def test_upsert_builds_points():
    client = MagicMock()
    store = QdrantVectorStore(client=client, collection="c")
    chunks = [_chunk(0), _chunk(1)]
    vectors = [[0.1, 0.2], [0.3, 0.4]]
    store.upsert(chunks, vectors)
    client.upsert.assert_called_once()
    kwargs = client.upsert.call_args.kwargs
    assert kwargs["collection_name"] == "c"
    assert len(kwargs["points"]) == 2
    payload0 = kwargs["points"][0].payload
    assert payload0["article_id"] == "abc"
    assert payload0["chunk_id"] == "abc:0000"
    assert payload0["section"] == "Heading"


def test_upsert_empty_is_noop():
    client = MagicMock()
    store = QdrantVectorStore(client=client, collection="c")
    store.upsert([], [])
    client.upsert.assert_not_called()


def test_upsert_length_mismatch_raises():
    client = MagicMock()
    store = QdrantVectorStore(client=client, collection="c")
    with pytest.raises(ValueError):
        store.upsert([_chunk(0)], [[0.1], [0.2]])


def test_upsert_wraps_qdrant_errors():
    client = MagicMock()
    client.upsert.side_effect = UnexpectedResponse(
        status_code=500, reason_phrase="boom", content=b"", headers=None
    )
    store = QdrantVectorStore(client=client, collection="c")
    with pytest.raises(VectorStoreUnavailableError):
        store.upsert([_chunk(0)], [[0.1]])


def test_search_returns_scored_chunks():
    client = MagicMock()
    point = SimpleNamespace(
        score=0.87,
        payload={
            "article_id": "abc",
            "chunk_id": "abc:0001",
            "text": "found text",
            "section": "History",
            "idx": 1,
            "source_url": "https://en.wikipedia.org/wiki/X",
        },
    )
    client.query_points.return_value = SimpleNamespace(points=[point])
    store = QdrantVectorStore(client=client, collection="c")
    out = store.search(article_id="abc", query_vector=[0.1, 0.2], k=3)
    assert len(out) == 1
    assert out[0].score == pytest.approx(0.87)
    assert out[0].chunk.section == "History"
    assert out[0].chunk.idx == 1


def test_search_wraps_qdrant_errors():
    client = MagicMock()
    client.query_points.side_effect = UnexpectedResponse(
        status_code=500, reason_phrase="boom", content=b"", headers=None
    )
    store = QdrantVectorStore(client=client, collection="c")
    with pytest.raises(VectorStoreUnavailableError):
        store.search("abc", [0.1], k=1)


def test_delete_article_filters_by_id():
    client = MagicMock()
    store = QdrantVectorStore(client=client, collection="c")
    store.delete_article("abc")
    client.delete.assert_called_once()


def test_delete_article_wraps_errors():
    client = MagicMock()
    client.delete.side_effect = UnexpectedResponse(
        status_code=500, reason_phrase="boom", content=b"", headers=None
    )
    store = QdrantVectorStore(client=client, collection="c")
    with pytest.raises(VectorStoreUnavailableError):
        store.delete_article("abc")


def test_point_uuid_is_stable():
    assert _point_uuid("abc:0000") == _point_uuid("abc:0000")
    assert _point_uuid("abc:0000") != _point_uuid("abc:0001")


def test_search_handles_missing_payload_fields():
    client = MagicMock()
    point = SimpleNamespace(score=0.5, payload=None)
    client.query_points.return_value = SimpleNamespace(points=[point])
    store = QdrantVectorStore(client=client, collection="c")
    out = store.search(article_id="abc", query_vector=[0.1], k=1)
    assert out[0].chunk.article_id == "abc"
    assert out[0].chunk.text == ""
