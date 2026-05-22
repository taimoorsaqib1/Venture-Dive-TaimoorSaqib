from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def sample_wiki_html(fixtures_dir: Path) -> str:
    return (fixtures_dir / "wiki" / "sample_article.html").read_text(encoding="utf-8")


@pytest.fixture
def disambig_wiki_html(fixtures_dir: Path) -> str:
    return (fixtures_dir / "wiki" / "disambiguation.html").read_text(encoding="utf-8")


@pytest.fixture
def stub_wiki_html(fixtures_dir: Path) -> str:
    return (fixtures_dir / "wiki" / "stub.html").read_text(encoding="utf-8")
