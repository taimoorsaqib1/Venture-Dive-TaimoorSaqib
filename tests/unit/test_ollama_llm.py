from __future__ import annotations

import httpx
import pytest
import respx

from app.clients.ollama_llm import OllamaLLMClient
from app.exceptions import LLMUnavailableError


@respx.mock
def test_summarise_happy_path():
    respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"content": "A neutral summary."}})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    assert client.summarise("article text") == "A neutral summary."


@respx.mock
def test_chat_happy_path():
    respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"content": "Grounded answer."}})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    out = client.chat(system="sys", context="ctx", question="q")
    assert out == "Grounded answer."


@respx.mock
def test_chat_sends_expected_payload():
    route = respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"content": "ok"}})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434/", model="llama3.2:3b")
    client.chat(system="S", context="C", question="Q")
    call = route.calls.last
    body = call.request.read().decode()
    import json

    payload = json.loads(body)
    assert payload["model"] == "llama3.2:3b"
    assert payload["stream"] is True
    assert payload["options"]["temperature"] == 0.2
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["role"] == "user"


@respx.mock
def test_http_error_wrapped():
    respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(500, json={"error": "boom"})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailableError):
        client.summarise("x")


@respx.mock
def test_connection_error_wrapped():
    respx.post("http://ollama:11434/api/chat").mock(side_effect=httpx.ConnectError("nope"))
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailableError):
        client.chat("s", "c", "q")


@respx.mock
def test_empty_content_raises():
    respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"content": "   "}})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailableError):
        client.summarise("x")


@respx.mock
def test_missing_message_raises():
    respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"done": True})
    )
    client = OllamaLLMClient(base_url="http://ollama:11434", model="llama3.2:3b")
    with pytest.raises(LLMUnavailableError):
        client.summarise("x")
