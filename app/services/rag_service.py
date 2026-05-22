from __future__ import annotations

from dataclasses import dataclass

from app.clients.protocols import EmbeddingClient, LLMClient, VectorStore

REFUSAL = "I could not find an answer to that in the article."

_SYSTEM_PROMPT = (
    "You answer questions strictly from the CONTEXT below, which is drawn from a single "
    "Wikipedia article. If the answer is not contained in the CONTEXT, reply exactly: "
    f'"{REFUSAL}" '
    "Do not use general knowledge. Do not speculate."
)


@dataclass(frozen=True)
class ChatResult:
    answer: str
    grounded: bool
    used_chunk_ids: tuple[str, ...]


class RAGService:
    def __init__(
        self,
        embedder: EmbeddingClient,
        vector_store: VectorStore,
        llm: LLMClient,
        top_k: int = 5,
        score_threshold: float = 0.25,
    ) -> None:
        self._embedder = embedder
        self._vector_store = vector_store
        self._llm = llm
        self._top_k = top_k
        self._score_threshold = score_threshold

    def answer(self, article_id: str, question: str) -> ChatResult:
        question = question.strip()
        if not question:
            return ChatResult(answer=REFUSAL, grounded=False, used_chunk_ids=())

        q_vector = self._embedder.embed_query(question)
        scored = self._vector_store.search(article_id, q_vector, k=self._top_k)

        if not scored or scored[0].score < self._score_threshold:
            return ChatResult(answer=REFUSAL, grounded=False, used_chunk_ids=())

        context_parts = [
            f"[Section: {s.chunk.section or 'Lede'}] {s.chunk.text}" for s in scored
        ]
        context = "\n---\n".join(context_parts)

        answer = self._llm.chat(system=_SYSTEM_PROMPT, context=context, question=question)
        return ChatResult(
            answer=answer,
            grounded=True,
            used_chunk_ids=tuple(s.chunk.chunk_id for s in scored),
        )
