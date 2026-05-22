from __future__ import annotations

from functools import lru_cache

import httpx
from qdrant_client import QdrantClient

from app.clients.ollama_embed import OllamaEmbeddingClient
from app.clients.ollama_llm import OllamaLLMClient
from app.clients.qdrant_store import QdrantVectorStore
from app.clients.wikipedia_scraper import RequestsWikipediaScraper
from app.config import Settings, get_settings
from app.services.article_meta import ArticleMetaStore
from app.services.chunker import Chunker
from app.services.ingest_service import IngestService
from app.services.rag_service import RAGService


@lru_cache(maxsize=1)
def _httpx_client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)


@lru_cache(maxsize=1)
def _llm_client() -> OllamaLLMClient:
    settings = get_settings()
    return OllamaLLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_llm_model,
        timeout=settings.ollama_timeout_seconds,
    )


@lru_cache(maxsize=1)
def _embed_client() -> OllamaEmbeddingClient:
    settings = get_settings()
    return OllamaEmbeddingClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
        timeout=settings.ollama_timeout_seconds,
        client=_httpx_client(settings.ollama_timeout_seconds),
    )


@lru_cache(maxsize=1)
def _vector_store() -> QdrantVectorStore:
    settings = get_settings()
    client = QdrantClient(url=settings.qdrant_url)
    store = QdrantVectorStore(
        client=client,
        collection=settings.qdrant_collection,
        vector_size=settings.qdrant_vector_size,
    )
    store.ensure_ready()
    return store


@lru_cache(maxsize=1)
def _meta_store() -> ArticleMetaStore:
    return ArticleMetaStore(db_path=get_settings().meta_db_path)


@lru_cache(maxsize=1)
def _scraper() -> RequestsWikipediaScraper:
    return RequestsWikipediaScraper()


@lru_cache(maxsize=1)
def _chunker() -> Chunker:
    settings = get_settings()
    return Chunker(
        chunk_size_tokens=settings.chunk_size_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
        max_chunks=settings.max_chunks_per_article,
    )


def get_settings_dep() -> Settings:
    return get_settings()


def get_ingest_service() -> IngestService:
    return IngestService(
        scraper=_scraper(),
        chunker=_chunker(),
        embedder=_embed_client(),
        vector_store=_vector_store(),
        llm=_llm_client(),
        meta_store=_meta_store(),
    )


def get_rag_service() -> RAGService:
    settings = get_settings()
    return RAGService(
        embedder=_embed_client(),
        vector_store=_vector_store(),
        llm=_llm_client(),
        top_k=settings.top_k,
        score_threshold=settings.score_threshold,
    )


def get_meta_store() -> ArticleMetaStore:
    return _meta_store()
