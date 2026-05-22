"""Hand-rolled fakes for the client protocols. Explicit > mock magic."""

from __future__ import annotations

from app.exceptions import LLMUnavailableError
from app.models import Article, Chunk, ScoredChunk, Section


class FakeWikipediaScraper:
    def __init__(self, article: Article | None = None, exc: Exception | None = None) -> None:
        self._article = article
        self._exc = exc
        self.last_url: str | None = None

    def fetch(self, url: str) -> Article:
        self.last_url = url
        if self._exc is not None:
            raise self._exc
        assert self._article is not None
        return self._article


class FakeEmbeddingClient:
    def __init__(self, dim: int = 4) -> None:
        self._dim = dim
        self.batches_seen: list[list[str]] = []
        self.queries_seen: list[str] = []

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        self.batches_seen.append(list(texts))
        return [[float(i % 7) / 10 for i in range(self._dim)] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        self.queries_seen.append(text)
        return [0.1] * self._dim


class FakeVectorStore:
    def __init__(self, search_results: list[ScoredChunk] | None = None) -> None:
        self._search_results = search_results or []
        self.upserts: list[tuple[list[Chunk], list[list[float]]]] = []
        self.deleted: list[str] = []
        self.ensure_called = 0
        self.searches: list[tuple[str, list[float], int]] = []

    def ensure_ready(self) -> None:
        self.ensure_called += 1

    def upsert(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        self.upserts.append((list(chunks), list(vectors)))

    def search(
        self, article_id: str, query_vector: list[float], k: int
    ) -> list[ScoredChunk]:
        self.searches.append((article_id, list(query_vector), k))
        return list(self._search_results)

    def delete_article(self, article_id: str) -> None:
        self.deleted.append(article_id)


class FakeLLMClient:
    def __init__(
        self,
        summary: str = "fake summary",
        answer: str = "fake answer",
        raise_on: str | None = None,
    ) -> None:
        self.summary = summary
        self.answer = answer
        self._raise_on = raise_on
        self.summarise_calls: list[str] = []
        self.chat_calls: list[tuple[str, str, str]] = []

    def summarise(self, text: str) -> str:
        if self._raise_on == "summarise":
            raise LLMUnavailableError("boom")
        self.summarise_calls.append(text)
        return self.summary

    def chat(self, system: str, context: str, question: str) -> str:
        if self._raise_on == "chat":
            raise LLMUnavailableError("boom")
        self.chat_calls.append((system, context, question))
        return self.answer


def make_article(article_id: str = "abc1234567890def", sections: int = 2) -> Article:
    secs = tuple(Section(heading=f"H{i}", text=f"body {i} text " * 30) for i in range(sections))
    full = "\n\n".join(f"{s.heading}\n{s.text}" for s in secs)
    return Article(
        article_id=article_id,
        source_url="https://en.wikipedia.org/wiki/X",
        title="Example",
        sections=secs,
        full_text=full,
    )


def make_chunk(idx: int = 0, article_id: str = "abc", text: str = "text") -> Chunk:
    return Chunk(
        article_id=article_id,
        chunk_id=f"{article_id}:{idx:04d}",
        text=text,
        section="H",
        idx=idx,
        source_url="https://en.wikipedia.org/wiki/X",
    )
