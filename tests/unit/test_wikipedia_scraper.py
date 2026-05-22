from __future__ import annotations

from unittest.mock import MagicMock

import pytest
import requests

from app.clients.wikipedia_scraper import (
    RequestsWikipediaScraper,
    _article_id,
    _canonicalize,
    parse_article_html,
)
from app.exceptions import ArticleFetchError, EmptyArticleError, InvalidUrlError


def test_parse_extracts_title_and_sections(sample_wiki_html: str) -> None:
    article = parse_article_html(sample_wiki_html, "https://en.wikipedia.org/wiki/Example_Topic")
    assert article.title == "Example Topic"
    headings = [s.heading for s in article.sections]
    assert "History" in headings
    assert "Applications" in headings
    assert "Criticism" in headings


def test_parse_drops_references_and_see_also(sample_wiki_html: str) -> None:
    article = parse_article_html(sample_wiki_html, "https://en.wikipedia.org/wiki/Example_Topic")
    headings = [s.heading for s in article.sections]
    assert "References" not in headings
    assert "See also" not in headings


def test_parse_strips_infobox_and_navbox(sample_wiki_html: str) -> None:
    article = parse_article_html(sample_wiki_html, "https://en.wikipedia.org/wiki/Example_Topic")
    assert "Infobox stuff" not in article.full_text
    assert "Navigation that should be stripped" not in article.full_text


def test_parse_preserves_list_items(sample_wiki_html: str) -> None:
    article = parse_article_html(sample_wiki_html, "https://en.wikipedia.org/wiki/Example_Topic")
    applications = next(s for s in article.sections if s.heading == "Applications")
    assert "- Engineering uses" in applications.text


def test_parse_disambiguation_raises(disambig_wiki_html: str) -> None:
    with pytest.raises(EmptyArticleError):
        parse_article_html(disambig_wiki_html, "https://en.wikipedia.org/wiki/Mercury")


def test_parse_too_short_raises(stub_wiki_html: str) -> None:
    with pytest.raises(EmptyArticleError):
        parse_article_html(stub_wiki_html, "https://en.wikipedia.org/wiki/Tiny_Article")


def test_canonicalize_strips_query_and_fragment() -> None:
    assert (
        _canonicalize("https://en.wikipedia.org/wiki/Topic?foo=bar#section")
        == "https://en.wikipedia.org/wiki/Topic"
    )


def test_article_id_is_stable_and_short() -> None:
    aid1 = _article_id("https://en.wikipedia.org/wiki/Topic")
    aid2 = _article_id("https://en.wikipedia.org/wiki/Topic")
    assert aid1 == aid2
    assert len(aid1) == 16


def test_article_id_differs_for_different_urls() -> None:
    aid1 = _article_id("https://en.wikipedia.org/wiki/A")
    aid2 = _article_id("https://en.wikipedia.org/wiki/B")
    assert aid1 != aid2


def test_scraper_rejects_non_wikipedia_url() -> None:
    scraper = RequestsWikipediaScraper(session=MagicMock())
    with pytest.raises(InvalidUrlError):
        scraper.fetch("https://example.com/page")


def test_scraper_rejects_malformed_url() -> None:
    scraper = RequestsWikipediaScraper(session=MagicMock())
    with pytest.raises(InvalidUrlError):
        scraper.fetch("not a url at all")


def test_scraper_wraps_network_error() -> None:
    session = MagicMock()
    session.headers = {}
    session.get.side_effect = requests.ConnectionError("boom")
    scraper = RequestsWikipediaScraper(session=session)
    with pytest.raises(ArticleFetchError):
        scraper.fetch("https://en.wikipedia.org/wiki/Topic")


def test_scraper_happy_path(sample_wiki_html: str) -> None:
    session = MagicMock()
    session.headers = {}
    response = MagicMock()
    response.text = sample_wiki_html
    response.raise_for_status = MagicMock()
    session.get.return_value = response

    scraper = RequestsWikipediaScraper(session=session)
    article = scraper.fetch("https://en.wikipedia.org/wiki/Example_Topic?foo=bar")

    assert article.title == "Example Topic"
    assert article.source_url == "https://en.wikipedia.org/wiki/Example_Topic"
    assert len(article.sections) >= 3


def test_scraper_http_error_wrapped() -> None:
    session = MagicMock()
    session.headers = {}
    response = MagicMock()
    response.raise_for_status.side_effect = requests.HTTPError("404")
    session.get.return_value = response
    scraper = RequestsWikipediaScraper(session=session)
    with pytest.raises(ArticleFetchError):
        scraper.fetch("https://en.wikipedia.org/wiki/Missing")
