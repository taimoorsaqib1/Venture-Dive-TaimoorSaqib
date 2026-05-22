from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.clients.protocols import EmbeddingClient, LLMClient, VectorStore, WikipediaScraper
from app.models import ArticleMeta
from app.services.article_meta import ArticleMetaStore
from app.services.chunker import Chunker

_MAX_SUMMARY_INPUT_CHARS = 3000
_EMBED_BATCH = 3  # small batches so progress updates fire frequently


@dataclass(frozen=True)
class IngestResult:
    article_id: str
    title: str
    summary: str
    source_url: str
    chunk_count: int
    truncated: bool


class IngestService:
    def __init__(
        self,
        scraper: WikipediaScraper,
        chunker: Chunker,
        embedder: EmbeddingClient,
        vector_store: VectorStore,
        llm: LLMClient,
        meta_store: ArticleMetaStore,
    ) -> None:
        self._scraper = scraper
        self._chunker = chunker
        self._embedder = embedder
        self._vector_store = vector_store
        self._llm = llm
        self._meta_store = meta_store

    def ingest(self, url: str, *, on_step: Callable[[str], None] | None = None) -> IngestResult:
        _step = on_step or (lambda _: None)

        _step("Scraping article…")
        article = self._scraper.fetch(url)

        _step("Chunking text…")
        self._vector_store.ensure_ready()
        self._vector_store.delete_article(article.article_id)
        chunking = self._chunker.split(article)

        n = len(chunking.chunks)
        _step(f"Embedding {n} chunk{'s' if n != 1 else ''}…")
        if chunking.chunks:
            all_vectors: list[list[float]] = []
            for i in range(0, n, _EMBED_BATCH):
                end = min(i + _EMBED_BATCH, n)
                _step(f"Embedding chunks {i + 1}–{end} of {n}…")
                batch_vecs = self._embedder.embed_batch(
                    [c.text for c in chunking.chunks[i:end]]
                )
                all_vectors.extend(batch_vecs)
            _step("Storing vectors in database…")
            self._vector_store.upsert(chunking.chunks, all_vectors)

        _step("Generating summary with LLM…")
        summary_input = article.full_text[:_MAX_SUMMARY_INPUT_CHARS]
        summary = self._llm.summarise(summary_input)

        meta = ArticleMeta(
            article_id=article.article_id,
            source_url=article.source_url,
            title=article.title,
            summary=summary,
            truncated=chunking.truncated,
        )
        self._meta_store.save(meta)

        return IngestResult(
            article_id=article.article_id,
            title=article.title,
            summary=summary,
            source_url=article.source_url,
            chunk_count=len(chunking.chunks),
            truncated=chunking.truncated,
        )
