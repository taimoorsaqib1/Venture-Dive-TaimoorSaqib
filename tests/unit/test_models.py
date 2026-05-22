from app.models import Article, ArticleMeta, Chunk, ScoredChunk, Section


def test_section_is_frozen():
    s = Section(heading="H", text="body")
    assert s.heading == "H"
    assert s.text == "body"


def test_article_equality():
    s = (Section("a", "b"),)
    a1 = Article(article_id="x", source_url="u", title="t", sections=s, full_text="f")
    a2 = Article(article_id="x", source_url="u", title="t", sections=s, full_text="f")
    assert a1 == a2


def test_chunk_and_scored_chunk():
    c = Chunk(article_id="a", chunk_id="a:0001", text="t", section="S", idx=1, source_url="u")
    sc = ScoredChunk(chunk=c, score=0.9)
    assert sc.chunk is c
    assert sc.score == 0.9


def test_article_meta_fields():
    m = ArticleMeta(article_id="a", source_url="u", title="t", summary="s", truncated=False)
    assert m.article_id == "a"
    assert m.truncated is False
