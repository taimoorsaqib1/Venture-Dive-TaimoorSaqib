from __future__ import annotations

import hashlib
from urllib.parse import urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

from app.exceptions import ArticleFetchError, EmptyArticleError, InvalidUrlError
from app.models import Article, Section

_STRIP_SELECTORS = (
    ".reference",
    ".references",
    ".reflist",
    ".navbox",
    ".infobox",
    ".sidebar",
    ".hatnote",
    ".mw-editsection",
    ".thumb",
    ".gallery",
    "table",
    "style",
    "script",
    "sup.reference",
)

_DROP_HEADINGS = {
    "references",
    "external links",
    "see also",
    "further reading",
    "notes",
    "bibliography",
    "citations",
    "sources",
}

_MIN_BODY_CHARS = 200
_USER_AGENT = "wiki-rag-chat/0.1 (educational take-home project)"


def _is_wikipedia_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return host.endswith(".wikipedia.org") and parsed.scheme in {"http", "https"}


def _canonicalize(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def _article_id(canonical_url: str) -> str:
    return hashlib.sha1(canonical_url.encode("utf-8")).hexdigest()[:16]


class RequestsWikipediaScraper:
    def __init__(self, session: requests.Session | None = None, timeout: float = 30.0) -> None:
        self._session = session or requests.Session()
        self._session.headers["User-Agent"] = _USER_AGENT
        self._timeout = timeout

    def fetch(self, url: str) -> Article:
        if not _is_wikipedia_url(url):
            raise InvalidUrlError()

        try:
            response = self._session.get(url, timeout=self._timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ArticleFetchError(str(exc)) from exc

        return parse_article_html(response.text, url)


def parse_article_html(html: str, source_url: str) -> Article:
    soup = BeautifulSoup(html, "lxml")

    if soup.select_one(".disambig") or soup.select_one("#disambigbox"):
        raise EmptyArticleError("Disambiguation page.")

    title_el = soup.select_one("h1#firstHeading") or soup.select_one("h1")
    title = title_el.get_text(strip=True) if title_el else "Untitled"

    content = soup.select_one("#mw-content-text .mw-parser-output") or soup.select_one(
        "#mw-content-text"
    )
    if content is None:
        raise EmptyArticleError("Article body not found.")

    for selector in _STRIP_SELECTORS:
        for tag in content.select(selector):
            tag.decompose()

    sections: list[Section] = []
    current_heading = ""
    buffer: list[str] = []

    def flush() -> None:
        text = "\n\n".join(p for p in (s.strip() for s in buffer) if p)
        if text and current_heading.lower() not in _DROP_HEADINGS:
            sections.append(Section(heading=current_heading, text=text))
        buffer.clear()

    for el in content.children:
        name = getattr(el, "name", None)
        if name is None:
            continue
        if name in {"h2", "h3"}:
            flush()
            heading_text = el.get_text(" ", strip=True)
            current_heading = heading_text
            continue
        if name == "p":
            paragraph = el.get_text(" ", strip=True)
            if paragraph:
                buffer.append(paragraph)
        elif name in {"ul", "ol"}:
            items = [li.get_text(" ", strip=True) for li in el.find_all("li", recursive=False)]
            items = [i for i in items if i]
            if items:
                buffer.append("\n".join(f"- {item}" for item in items))
    flush()

    full_text = "\n\n".join(
        f"{s.heading}\n{s.text}" if s.heading else s.text for s in sections
    ).strip()

    if len(full_text) < _MIN_BODY_CHARS:
        raise EmptyArticleError("Article body is too short.")

    canonical = _canonicalize(source_url)
    return Article(
        article_id=_article_id(canonical),
        source_url=canonical,
        title=title,
        sections=tuple(sections),
        full_text=full_text,
    )
