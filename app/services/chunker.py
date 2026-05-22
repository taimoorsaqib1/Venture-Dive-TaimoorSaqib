from __future__ import annotations

from dataclasses import dataclass

import tiktoken

from app.models import Article, Chunk


@dataclass(frozen=True)
class ChunkingResult:
    chunks: list[Chunk]
    truncated: bool


_ENCODING = "cl100k_base"


class Chunker:
    def __init__(
        self,
        chunk_size_tokens: int = 512,
        overlap_tokens: int = 64,
        max_chunks: int = 200,
    ) -> None:
        if chunk_size_tokens <= 0:
            raise ValueError("chunk_size_tokens must be positive")
        if overlap_tokens < 0 or overlap_tokens >= chunk_size_tokens:
            raise ValueError("overlap_tokens must be in [0, chunk_size_tokens)")
        self._chunk_size = chunk_size_tokens
        self._overlap = overlap_tokens
        self._max_chunks = max_chunks
        self._encoder = tiktoken.get_encoding(_ENCODING)

    def split(self, article: Article) -> ChunkingResult:
        chunks: list[Chunk] = []
        truncated = False
        idx = 0

        for section in article.sections:
            for piece in self._split_section(section.text):
                if idx >= self._max_chunks:
                    truncated = True
                    break
                chunks.append(
                    Chunk(
                        article_id=article.article_id,
                        chunk_id=f"{article.article_id}:{idx:04d}",
                        text=piece,
                        section=section.heading,
                        idx=idx,
                        source_url=article.source_url,
                    )
                )
                idx += 1
            if truncated:
                break

        return ChunkingResult(chunks=chunks, truncated=truncated)

    def _split_section(self, text: str) -> list[str]:
        tokens = self._encoder.encode(text)
        if not tokens:
            return []
        if len(tokens) <= self._chunk_size:
            return [text]

        pieces: list[str] = []
        step = self._chunk_size - self._overlap
        for start in range(0, len(tokens), step):
            window = tokens[start : start + self._chunk_size]
            if not window:
                break
            pieces.append(self._encoder.decode(window))
            if start + self._chunk_size >= len(tokens):
                break
        return pieces
