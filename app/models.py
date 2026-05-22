from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    heading: str
    text: str


@dataclass(frozen=True)
class Article:
    article_id: str
    source_url: str
    title: str
    sections: tuple[Section, ...]
    full_text: str


@dataclass(frozen=True)
class Chunk:
    article_id: str
    chunk_id: str
    text: str
    section: str
    idx: int
    source_url: str


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float


@dataclass(frozen=True)
class ArticleMeta:
    article_id: str
    source_url: str
    title: str
    summary: str
    truncated: bool
