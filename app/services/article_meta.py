from __future__ import annotations

import sqlite3
from pathlib import Path

from app.models import ArticleMeta

_SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    article_id TEXT PRIMARY KEY,
    source_url TEXT NOT NULL,
    title      TEXT NOT NULL,
    summary    TEXT NOT NULL,
    truncated  INTEGER NOT NULL DEFAULT 0
);
"""


class ArticleMetaStore:
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def save(self, meta: ArticleMeta) -> None:
        self._conn.execute(
            """
            INSERT INTO articles (article_id, source_url, title, summary, truncated)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(article_id) DO UPDATE SET
                source_url=excluded.source_url,
                title=excluded.title,
                summary=excluded.summary,
                truncated=excluded.truncated
            """,
            (meta.article_id, meta.source_url, meta.title, meta.summary, int(meta.truncated)),
        )
        self._conn.commit()

    def get(self, article_id: str) -> ArticleMeta | None:
        row = self._conn.execute(
            "SELECT article_id, source_url, title, summary, truncated FROM articles WHERE article_id = ?",
            (article_id,),
        ).fetchone()
        if row is None:
            return None
        return ArticleMeta(
            article_id=row["article_id"],
            source_url=row["source_url"],
            title=row["title"],
            summary=row["summary"],
            truncated=bool(row["truncated"]),
        )

    def delete(self, article_id: str) -> None:
        self._conn.execute("DELETE FROM articles WHERE article_id = ?", (article_id,))
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()
