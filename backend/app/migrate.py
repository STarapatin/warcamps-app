from __future__ import annotations

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.db import get_engine, init_engine

log = logging.getLogger(__name__)


def _alembic_cfg() -> Config:
    base = Path(__file__).resolve().parent.parent
    return Config(str(base / "alembic.ini"))


def run_db_migrations() -> None:
    init_engine()
    engine = get_engine()
    if engine is None:
        return
    cfg = _alembic_cfg()
    script = ScriptDirectory.from_config(cfg)
    head_rev = script.get_current_head()
    if head_rev is None:
        log.warning("Alembic: нет head-ревизии, пропуск миграций")
        return

    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        current = ctx.get_current_revision()

    insp = inspect(engine)
    has_av = insp.has_table("alembic_version")
    has_legacy = insp.has_table("users") or insp.has_table("sessions")

    if not has_av and has_legacy:
        log.warning(
            "БД уже содержит таблицы без alembic_version — ставим stamp %s",
            head_rev,
        )
        command.stamp(cfg, head_rev)
        return

    if current == head_rev:
        return

    command.upgrade(cfg, "head")
