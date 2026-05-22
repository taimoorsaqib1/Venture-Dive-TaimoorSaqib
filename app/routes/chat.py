from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.dependencies import get_rag_service
from app.exceptions import AppError
from app.services.rag_service import RAGService

router = APIRouter()
_templates = Jinja2Templates(directory="app/templates")


@router.post("/chat", response_class=HTMLResponse)
def chat(
    request: Request,
    article_id: str = Form(...),
    question: str = Form(...),
    service: RAGService = Depends(get_rag_service),
) -> HTMLResponse:
    try:
        result = service.answer(article_id=article_id, question=question)
    except AppError as exc:
        return _templates.TemplateResponse(
            request,
            "error.html",
            {"message": exc.user_message},
            status_code=exc.status_code,
        )

    return _templates.TemplateResponse(
        request,
        "chat_message.html",
        {"question": question, "answer": result.answer, "grounded": result.grounded},
    )
