from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ollama_base_url: str = "http://ollama:11434"
    ollama_llm_model: str = "llama3.2:1b"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_timeout_seconds: float = 900.0

    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "wiki_chunks"
    qdrant_vector_size: int = 768

    chunk_size_tokens: int = 512
    chunk_overlap_tokens: int = 64
    max_chunks_per_article: int = 200

    top_k: int = 5
    score_threshold: float = 0.25

    meta_db_path: str = "/data/meta.sqlite"

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
