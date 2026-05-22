class AppError(Exception):
    """Base for typed application errors. Each subclass maps to a user-visible message."""

    status_code: int = 500
    user_message: str = "Something went wrong."

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.user_message)
        self.detail = detail or self.user_message


class InvalidUrlError(AppError):
    status_code = 400
    user_message = "URL must be a Wikipedia article."


class ArticleFetchError(AppError):
    status_code = 502
    user_message = "Could not fetch that article."


class EmptyArticleError(AppError):
    status_code = 422
    user_message = "Article is empty or a disambiguation page."


class LLMUnavailableError(AppError):
    status_code = 503
    user_message = "Local LLM is not reachable. Check that Ollama is running and the model is pulled."


class VectorStoreUnavailableError(AppError):
    status_code = 503
    user_message = "Vector store is not reachable."


class EmbeddingError(AppError):
    status_code = 502
    user_message = "Embedding model is not loaded or returned an invalid response."
