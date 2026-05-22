from __future__ import annotations

import httpx
import pytest
import respx

from app.clients.ollama_embed import OllamaEmbeddingClient
from app.exceptions import EmbeddingError


@respx.mock
def test_embed_batch_happy_path():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(200, json={"embeddings": [[0.1, 0.2], [0.3, 0.4]]})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    out = client.embed_batch(["a", "b"])
    assert out == [[0.1, 0.2], [0.3, 0.4]]


def test_embed_empty_returns_empty():
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    assert client.embed_batch([]) == []


@respx.mock
def test_embed_query_unwraps_single_vector():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(200, json={"embeddings": [[1.0, 2.0, 3.0]]})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    assert client.embed_query("hello") == [1.0, 2.0, 3.0]


@respx.mock
def test_http_error_wrapped():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(500, json={"error": "boom"})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    with pytest.raises(EmbeddingError):
        client.embed_batch(["x"])


@respx.mock
def test_connection_error_wrapped():
    respx.post("http://ollama:11434/api/embed").mock(side_effect=httpx.ConnectError("nope"))
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    with pytest.raises(EmbeddingError):
        client.embed_batch(["x"])


@respx.mock
def test_mismatched_response_length_raises():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(200, json={"embeddings": [[0.1]]})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    with pytest.raises(EmbeddingError):
        client.embed_batch(["a", "b"])


@respx.mock
def test_empty_vector_raises():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(200, json={"embeddings": [[]]})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    with pytest.raises(EmbeddingError):
        client.embed_batch(["a"])


@respx.mock
def test_missing_embeddings_key_raises():
    respx.post("http://ollama:11434/api/embed").mock(
        return_value=httpx.Response(200, json={"oops": "no key"})
    )
    client = OllamaEmbeddingClient(base_url="http://ollama:11434", model="nomic-embed-text")
    with pytest.raises(EmbeddingError):
        client.embed_batch(["a"])
