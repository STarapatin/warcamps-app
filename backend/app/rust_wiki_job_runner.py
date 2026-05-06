"""Фоновый запуск задач «Rust Wiki» через docker compose exec web (`npm run wiki-catalog`)."""

from __future__ import annotations

import shlex
import subprocess
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import AdminRustWikiJob
from app.rust_wiki_compose import compose_exec_web_shell
from app.config import get_settings

MAX_LOG_CHARS = 120_000


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def _append_log(db: Session, job: AdminRustWikiJob, text: str) -> None:
    line = f"\n[{_ts()}] {text}"
    merged = job.log_text + line
    if len(merged) > MAX_LOG_CHARS:
        merged = "--- …лог обрезан… ---\n" + merged[-MAX_LOG_CHARS:]
    job.log_text = merged.strip()
    db.commit()


def _run_npm(
    workspace: Path,
    project: str,
    web_app_dir: str,
    npm_run: str,
    timeout_sec: float,
    db: Session,
    job: AdminRustWikiJob,
) -> int:
    _append_log(db, job, f"$ docker compose exec web → npm run {npm_run}")
    proc = compose_exec_web_shell(
        workspace,
        project,
        f"cd {shlex.quote(web_app_dir)} && npm run {npm_run}",
        timeout_sec=timeout_sec,
    )
    if proc.stdout and proc.stdout.strip():
        _append_log(db, job, "--- stdout ---\n" + proc.stdout.rstrip())
    if proc.stderr and proc.stderr.strip():
        _append_log(db, job, "--- stderr ---\n" + proc.stderr.rstrip())
    _append_log(db, job, f"Exit code: {proc.returncode}")
    return proc.returncode


def run_admin_rust_wiki_job(job_id: uuid.UUID) -> None:
    from app.db import get_session_local

    SessionLocal = get_session_local()
    db = SessionLocal()
    try:
        job = db.get(AdminRustWikiJob, job_id)
        if job is None:
            return

        settings = get_settings()
        raw_root = settings.rust_wiki_workspace_root
        if not raw_root or not raw_root.strip():
            job.status = "failed"
            job.error_hint = "Не задан RUST_WIKI_WORKSPACE_ROOT (в dev см. compose.dev.yaml для api)."
            job.finished_at = datetime.now(timezone.utc)
            job.log_text = (job.log_text + f"\n[{_ts()}] {job.error_hint}").strip()
            db.commit()
            return

        ws = Path(raw_root.strip())
        project = settings.rust_wiki_compose_project.strip() or "warcamps"
        web_app_dir = settings.rust_wiki_web_app_dir.strip().rstrip("/") or "/app"

        docker_sock_ok = Path("/var/run/docker.sock").exists()

        job.status = "running"
        db.commit()

        try:
            if not docker_sock_ok:
                raise RuntimeError("Нет /var/run/docker.sock — монтируйте сокет в контейнер api (только dev).")

            if job.step != "catalog":
                job.status = "failed"
                job.error_hint = (
                    "Поддерживается только шаг catalog (сборка items.catalog.json). "
                    "HTML/Cloudflare Playwright выполняются локально: tools/rust-wiki-mirror/."
                )
                job.finished_at = datetime.now(timezone.utc)
                db.commit()
                return

            steps: list[tuple[str, float]] = [("wiki-catalog", 240.0)]

            for npm_run, to in steps:
                code = _run_npm(ws, project, web_app_dir, npm_run, to, db, job)
                if code != 0:
                    job.status = "failed"
                    job.error_hint = f"Команда npm run {npm_run} завершилась с кодом {code}"
                    job.finished_at = datetime.now(timezone.utc)
                    db.commit()
                    return

            job.status = "success"
            job.finished_at = datetime.now(timezone.utc)
            _append_log(db, job, "Готово.")
            db.commit()
        except subprocess.TimeoutExpired as exc:
            _append_log(db, job, f"Timeout после {exc.timeout}s: {exc}")
            job.status = "failed"
            job.error_hint = f"Timeout ({exc.timeout}s)"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            tb = traceback.format_exc()
            _append_log(db, job, f"Ошибка: {exc}\n{tb}")
            job.status = "failed"
            job.error_hint = str(exc)[:2000]
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
