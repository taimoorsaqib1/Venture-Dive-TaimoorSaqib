from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.dependencies import get_ingest_service
from app.exceptions import AppError
from app.services.ingest_service import IngestResult, IngestService

router = APIRouter()
_templates = Jinja2Templates(directory="app/templates")


# ---------------------------------------------------------------------------
# In-memory job store
# ---------------------------------------------------------------------------

@dataclass
class _Job:
    steps_done: list[str] = field(default_factory=list)
    current: str = "Starting…"
    done: bool = False
    error: str | None = None
    result: IngestResult | None = None


_jobs: dict[str, _Job] = {}
_lock = threading.Lock()


def _run(job_id: str, url: str, service: IngestService) -> None:
    with _lock:
        job = _jobs[job_id]

    def on_step(msg: str) -> None:
        with _lock:
            if job.current:
                job.steps_done.append(job.current)
            job.current = msg

    try:
        result = service.ingest(url, on_step=on_step)
        with _lock:
            if job.current:
                job.steps_done.append(job.current)
            job.current = ""
            job.result = result
            job.done = True
    except AppError as exc:
        with _lock:
            job.error = exc.user_message
            job.done = True


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/ingest", response_class=HTMLResponse)
def ingest_start(
    request: Request,
    url: str = Form(...),
    service: IngestService = Depends(get_ingest_service),
) -> HTMLResponse:
    job_id = uuid.uuid4().hex
    with _lock:
        _jobs[job_id] = _Job()
    threading.Thread(target=_run, args=(job_id, url, service), daemon=True).start()
    return _templates.TemplateResponse(
        request,
        "ingest_progress.html",
        {"job_id": job_id, "steps_done": [], "current": "Starting…"},
    )


@router.get("/ingest/status/{job_id}", response_class=HTMLResponse)
def ingest_status(request: Request, job_id: str) -> HTMLResponse:
    with _lock:
        job = _jobs.get(job_id)
        if not job:
            return _templates.TemplateResponse(
                request,
                "ingest_progress.html",
                {"job_id": job_id, "steps_done": [], "current": None,
                 "stopped": True, "stop_message": "Session expired — the server restarted mid-ingest. Please try again."},
            )
        steps_done = list(job.steps_done)
        current = job.current
        done = job.done
        error = job.error
        result = job.result

    if error:
        with _lock:
            _jobs.pop(job_id, None)
        return _templates.TemplateResponse(
            request,
            "ingest_progress.html",
            {"job_id": job_id, "steps_done": [], "current": None,
             "stopped": True, "stop_message": error},
        )

    if done and result:
        with _lock:
            _jobs.pop(job_id, None)
        return _templates.TemplateResponse(
            request,
            "summary_panel.html",
            {
                "article_id": result.article_id,
                "title": result.title,
                "summary": result.summary,
                "source_url": result.source_url,
                "truncated": result.truncated,
                "chunk_count": result.chunk_count,
            },
        )

    return _templates.TemplateResponse(
        request,
        "ingest_progress.html",
        {"job_id": job_id, "steps_done": steps_done, "current": current},
    )
