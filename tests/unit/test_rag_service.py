from __future__ import annotations

from app.models import ScoredChunk
from app.services.rag_service import REFUSAL, RAGService
from tests.fakes import FakeEmbeddingClient, FakeLLMClient, FakeVectorStore, make_chunk


def _scored(idx: int, score: float) -> ScoredChunk:
    return ScoredChunk(chunk=make_chunk(idx=idx, text=f"chunk-{idx}"), score=score)


def test_answer_grounded_happy_path():
    vs = FakeVectorStore(search_results=[_scored(0, 0.9), _scored(1, 0.7)])
    embedder = FakeEmbeddingClient(dim=4)
    llm = FakeLLMClient(answer="grounded answer")
    svc = RAGService(embedder=embedder, vector_store=vs, llm=llm, top_k=2, score_threshold=0.25)
    result = svc.answer(article_id="abc", question="what is X?")
    assert result.grounded is True
    assert result.answer == "grounded answer"
    assert result.used_chunk_ids == ("abc:0000", "abc:0001")
    assert vs.searches == [("abc", [0.1, 0.1, 0.1, 0.1], 2)]


def test_answer_refuses_when_no_results():
    vs = FakeVectorStore(search_results=[])
    llm = FakeLLMClient(answer="should not be called")
    svc = RAGService(embedder=FakeEmbeddingClient(), vector_store=vs, llm=llm)
    result = svc.answer(article_id="abc", question="anything?")
    assert result.answer == REFUSAL
    assert result.grounded is False
    assert llm.chat_calls == []


def test_answer_refuses_when_top_score_below_threshold():
    vs = FakeVectorStore(search_results=[_scored(0, 0.1), _scored(1, 0.05)])
    llm = FakeLLMClient(answer="should not be called")
    svc = RAGService(
        embedder=FakeEmbeddingClient(), vector_store=vs, llm=llm, score_threshold=0.25
    )
    result = svc.answer(article_id="abc", question="anything?")
    assert result.answer == REFUSAL
    assert llm.chat_calls == []


def test_answer_empty_question_refuses():
    vs = FakeVectorStore(search_results=[_scored(0, 0.9)])
    llm = FakeLLMClient(answer="should not be called")
    svc = RAGService(embedder=FakeEmbeddingClient(), vector_store=vs, llm=llm)
    result = svc.answer(article_id="abc", question="   ")
    assert result.answer == REFUSAL
    assert vs.searches == []


def test_prompt_includes_section_headings():
    chunks = [
        ScoredChunk(
            chunk=make_chunk(idx=0, text="some history text").__class__(
                article_id="abc",
                chunk_id="abc:0000",
                text="some history text",
                section="History",
                idx=0,
                source_url="u",
            ),
            score=0.9,
        )
    ]
    vs = FakeVectorStore(search_results=chunks)
    llm = FakeLLMClient(answer="A")
    svc = RAGService(embedder=FakeEmbeddingClient(), vector_store=vs, llm=llm)
    svc.answer(article_id="abc", question="when?")
    _system, context, question = llm.chat_calls[0]
    assert "[Section: History]" in context
    assert "some history text" in context
    assert question == "when?"


def test_top_k_passed_through():
    vs = FakeVectorStore(search_results=[_scored(0, 0.9)])
    svc = RAGService(
        embedder=FakeEmbeddingClient(),
        vector_store=vs,
        llm=FakeLLMClient(),
        top_k=7,
    )
    svc.answer(article_id="abc", question="q?")
    assert vs.searches[0][2] == 7


def test_refusal_string_is_exact_contract():
    assert REFUSAL == "I could not find an answer to that in the article."


def test_lede_section_label_used_when_heading_blank():
    chunks = [
        ScoredChunk(
            chunk=make_chunk(idx=0, text="lede text").__class__(
                article_id="abc",
                chunk_id="abc:0000",
                text="lede text",
                section="",
                idx=0,
                source_url="u",
            ),
            score=0.9,
        )
    ]
    vs = FakeVectorStore(search_results=chunks)
    llm = FakeLLMClient(answer="A")
    svc = RAGService(embedder=FakeEmbeddingClient(), vector_store=vs, llm=llm)
    svc.answer(article_id="abc", question="q?")
    _system, context, _ = llm.chat_calls[0]
    assert "[Section: Lede]" in context
