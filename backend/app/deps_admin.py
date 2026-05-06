from __future__ import annotations

from secrets import compare_digest
from typing import Annotated

from fastapi import Header, HTTPException

from app.config import get_settings


def require_admin_api_secret(
    x_warcamps_admin_secret: Annotated[
        str | None,
        Header(alias="X-WarCamps-Admin-Secret"),
    ] = None,
) -> None:
    expected = get_settings().admin_api_secret
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Сервер не настроен: задайте ADMIN_API_SECRET",
        )
    if not x_warcamps_admin_secret or not compare_digest(
        x_warcamps_admin_secret,
        expected,
    ):
        raise HTTPException(status_code=401, detail="Неверный секрет админ-API")
