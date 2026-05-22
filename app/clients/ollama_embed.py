from __future__ import annotations

import httpx

from app.exceptions import EmbeddingError


class OllamaEmbeddingClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._client = client or httpx.Client(timeout=timeout)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        payload = {"model": self._model, "input": texts}
        try:
            response = self._client.post(f"{self._base_url}/api/embed", json=payload)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise EmbeddingError(str(exc)) from exc

        data = response.json()
        vectors = data.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise EmbeddingError("Embedding response shape did not match input.")
        for vec in vectors:
            if not isinstance(vec, list) or not vec:
                raise EmbeddingError("Embedding model returned an empty vector.")
        return vectors

    def embed_query(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]
