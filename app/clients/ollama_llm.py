from __future__ import annotations

import json
import httpx

from app.exceptions import LLMUnavailableError

_SUMMARY_SYSTEM = (
    "You are an editor producing a neutral, factual summary of a Wikipedia article. "
    "Write 150-250 words. Cover the article's main subject, key facts, and notable sections. "
    "Do not introduce information that is not in the article. Do not include a preamble."
)


class OllamaLLMClient:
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

    def summarise(self, text: str) -> str:
        return self._chat(
            messages=[
                {"role": "system", "content": _SUMMARY_SYSTEM},
                {"role": "user", "content": f"ARTICLE:\n{text}"},
            ]
        )

    def chat(self, system: str, context: str, question: str) -> str:
        user_content = f"CONTEXT:\n{context}\n\nQUESTION:\n{question}"
        return self._chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ]
        )

    def _chat(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.2},
        }
        try:
            # Create a fresh client per call — LLM calls are long-running and
            # infrequent; reusing pooled connections causes stale-connection
            # errors on the second+ request after a completed stream.
            with httpx.Client(timeout=self._timeout) as client:
                with client.stream(
                    "POST", f"{self._base_url}/api/chat", json=payload
                ) as response:
                    response.raise_for_status()
                    parts: list[str] = []
                    for line in response.iter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        token = (chunk.get("message") or {}).get("content", "")
                        if token:
                            parts.append(token)
                    content = "".join(parts)
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(str(exc)) from exc

        if not content.strip():
            raise LLMUnavailableError("Empty response from LLM.")
        return content.strip()
