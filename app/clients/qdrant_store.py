from __future__ import annotations

import hashlib
import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.exceptions import VectorStoreUnavailableError
from app.models import Chunk, ScoredChunk


def _point_uuid(chunk_id: str) -> str:
    digest = hashlib.sha1(chunk_id.encode("utf-8")).hexdigest()
    return str(uuid.UUID(digest[:32]))


class QdrantVectorStore:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        vector_size: int = 768,
    ) -> None:
        self._client = client
        self._collection = collection
        self._vector_size = vector_size

    def ensure_ready(self) -> None:
        try:
            if not self._client.collection_exists(self._collection):
                self._client.create_collection(
                    collection_name=self._collection,
                    vectors_config=qm.VectorParams(
                        size=self._vector_size, distance=qm.Distance.COSINE
                    ),
                )
                self._client.create_payload_index(
                    collection_name=self._collection,
                    field_name="article_id",
                    field_schema=qm.PayloadSchemaType.KEYWORD,
                )
        except (UnexpectedResponse, ResponseHandlingException) as exc:
            raise VectorStoreUnavailableError(str(exc)) from exc

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        if not chunks:
            return
        points = [
            qm.PointStruct(
                id=_point_uuid(c.chunk_id),
                vector=v,
                payload={
                    "article_id": c.article_id,
                    "chunk_id": c.chunk_id,
                    "text": c.text,
                    "section": c.section,
                    "idx": c.idx,
                    "source_url": c.source_url,
                },
            )
            for c, v in zip(chunks, vectors, strict=True)
        ]
        try:
            self._client.upsert(collection_name=self._collection, points=points)
        except (UnexpectedResponse, ResponseHandlingException) as exc:
            raise VectorStoreUnavailableError(str(exc)) from exc

    def search(
        self, article_id: str, query_vector: list[float], k: int
    ) -> list[ScoredChunk]:
        flt = qm.Filter(
            must=[
                qm.FieldCondition(
                    key="article_id", match=qm.MatchValue(value=article_id)
                )
            ]
        )
        try:
            hits = self._client.query_points(
                collection_name=self._collection,
                query=query_vector,
                query_filter=flt,
                limit=k,
                with_payload=True,
            ).points
        except (UnexpectedResponse, ResponseHandlingException) as exc:
            raise VectorStoreUnavailableError(str(exc)) from exc

        results: list[ScoredChunk] = []
        for hit in hits:
            payload = hit.payload or {}
            chunk = Chunk(
                article_id=payload.get("article_id", article_id),
                chunk_id=payload.get("chunk_id", ""),
                text=payload.get("text", ""),
                section=payload.get("section", ""),
                idx=int(payload.get("idx", 0)),
                source_url=payload.get("source_url", ""),
            )
            results.append(ScoredChunk(chunk=chunk, score=float(hit.score)))
        return results

    def delete_article(self, article_id: str) -> None:
        flt = qm.Filter(
            must=[
                qm.FieldCondition(
                    key="article_id", match=qm.MatchValue(value=article_id)
                )
            ]
        )
        try:
            self._client.delete(
                collection_name=self._collection,
                points_selector=qm.FilterSelector(filter=flt),
            )
        except (UnexpectedResponse, ResponseHandlingException) as exc:
            raise VectorStoreUnavailableError(str(exc)) from exc
