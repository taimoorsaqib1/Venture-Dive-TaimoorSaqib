from app.exceptions import (
    AppError,
    ArticleFetchError,
    EmbeddingError,
    EmptyArticleError,
    InvalidUrlError,
    LLMUnavailableError,
    VectorStoreUnavailableError,
)


def test_app_error_default_message():
    err = AppError()
    assert err.detail == AppError.user_message


def test_app_error_custom_detail():
    err = ArticleFetchError("timeout after 30s")
    assert err.detail == "timeout after 30s"
    assert err.status_code == 502


def test_typed_status_codes():
    assert InvalidUrlError().status_code == 400
    assert EmptyArticleError().status_code == 422
    assert LLMUnavailableError().status_code == 503
    assert VectorStoreUnavailableError().status_code == 503
    assert EmbeddingError().status_code == 502
