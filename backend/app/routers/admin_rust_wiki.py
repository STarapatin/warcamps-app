from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps_admin import require_admin_api_secret
from app.config import get_settings
from app.models import AdminRustWikiJob
from app.rust_wiki_job_runner import run_admin_rust_wiki_job

router = APIRouter(prefix="/v1/admin", tags=["admin-rust-wiki"])


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def _check_rust_wiki_stack() -> None:
    settings = get_settings()
    raw = settings.rust_wiki_workspace_root
    if not raw or not raw.strip():
        raise HTTPException(
            status_code=503,
            detail="Парсер вики недоступен: не задан RUST_WIKI_WORKSPACE_ROOT на API.",
        )
    ws = Path(raw.strip())
    if not ws.is_dir() or not (ws / "compose.yaml").is_file():
        raise HTTPException(
            status_code=503,
            detail=f"Некорректный путь каталога репозитория: {ws}",
        )
    if not Path("/var/run/docker.sock").exists():
        raise HTTPException(
            status_code=503,
            detail="Нет доступа к Docker (/var/run/docker.sock). У dev-контейнера api должен быть смонтирован сокет.",
        )


class RustWikiJobCreate(BaseModel):
    step: Literal["catalog"]


def _serialize(job: AdminRustWikiJob) -> dict[str, object | None]:
    return {
        "id": str(job.id),
        "step": job.step,
        "status": job.status,
        "logText": job.log_text or "",
        "errorHint": job.error_hint,
        "createdAt": job.created_at.isoformat() if job.created_at else None,
        "finishedAt": job.finished_at.isoformat() if job.finished_at else None,
    }


@router.get(
    "/rust-wiki/jobs",
    dependencies=[Depends(require_admin_api_secret)],
)
def list_rust_wiki_jobs(limit: int = 30, db: Session = Depends(get_db)) -> dict[str, object]:
    limit = max(1, min(limit, 100))
    rows = db.scalars(
        select(AdminRustWikiJob)
        .order_by(desc(AdminRustWikiJob.created_at))
        .limit(limit),
    ).all()
    return {"jobs": [_serialize(r) for r in rows]}


@router.get(
    "/rust-wiki/jobs/{job_id}",
    dependencies=[Depends(require_admin_api_secret)],
)
def get_rust_wiki_job(job_id: UUID, db: Session = Depends(get_db)) -> dict[str, object]:
    row = db.get(AdminRustWikiJob, job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="job not found")
    return {"job": _serialize(row)}


@router.post(
    "/rust-wiki/jobs",
    dependencies=[Depends(require_admin_api_secret)],
)
def enqueue_rust_wiki_job(
    payload: RustWikiJobCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    _check_rust_wiki_stack()

    row = AdminRustWikiJob(
        step=payload.step,
        status="pending",
        log_text=f"[{_utc_stamp()}] В очереди: step={payload.step}",
        error_hint=None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    background_tasks.add_task(run_admin_rust_wiki_job, row.id)

    return {"job": _serialize(row)}
