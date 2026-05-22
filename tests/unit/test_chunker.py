from __future__ import annotations

import pytest

from app.models import Article, Section
from app.services.chunker import Chunker


def _article(sections: list[Section]) -> Article:
    full = "\n\n".join(f"{s.heading}\n{s.text}" if s.heading else s.text for s in sections)
    return Article(
        article_id="abc1234567890def",
        source_url="https://en.wikipedia.org/wiki/X",
        title="X",
        sections=tuple(sections),
        full_text=full,
    )


def test_chunker_invalid_size_raises():
    with pytest.raises(ValueError):
        Chunker(chunk_size_tokens=0)


def test_chunker_invalid_overlap_raises():
    with pytest.raises(ValueError):
        Chunker(chunk_size_tokens=100, overlap_tokens=100)


def test_short_article_is_one_chunk_per_section():
    article = _article([
        Section("Intro", "This is a short intro section."),
        Section("Details", "And a short details section."),
    ])
    result = Chunker(chunk_size_tokens=200, overlap_tokens=20).split(article)
    assert len(result.chunks) == 2
    assert [c.section for c in result.chunks] == ["Intro", "Details"]
    assert result.chunks[0].chunk_id == "abc1234567890def:0000"
    assert result.chunks[1].chunk_id == "abc1234567890def:0001"
    assert result.truncated is False


def test_long_section_is_split_with_overlap():
    long_text = " ".join(["word"] * 2000)
    article = _article([Section("Long", long_text)])
    result = Chunker(chunk_size_tokens=200, overlap_tokens=40).split(article)
    assert len(result.chunks) > 1
    assert all(c.section == "Long" for c in result.chunks)
    assert result.truncated is False
    for i in range(len(result.chunks)):
        assert result.chunks[i].idx == i


def test_truncation_when_max_chunks_exceeded():
    long_text = " ".join(["word"] * 5000)
    article = _article([Section("Long", long_text)])
    result = Chunker(chunk_size_tokens=100, overlap_tokens=10, max_chunks=3).split(article)
    assert len(result.chunks) == 3
    assert result.truncated is True


def test_empty_section_produces_no_chunks():
    article = _article([Section("Empty", "")])
    result = Chunker().split(article)
    assert result.chunks == []
    assert result.truncated is False


def test_chunk_metadata_preserved():
    article = _article([Section("Heading", "Some text here.")])
    result = Chunker(chunk_size_tokens=200).split(article)
    c = result.chunks[0]
    assert c.article_id == "abc1234567890def"
    assert c.source_url == "https://en.wikipedia.org/wiki/X"
    assert c.section == "Heading"


def test_chunks_have_overlapping_tokens():
    text = " ".join([f"word{i}" for i in range(1000)])
    article = _article([Section("X", text)])
    result = Chunker(chunk_size_tokens=100, overlap_tokens=20).split(article)
    assert len(result.chunks) >= 2
    first_end = result.chunks[0].text.split()[-5:]
    second_start = result.chunks[1].text.split()[:25]
    assert any(w in second_start for w in first_end)
