from __future__ import annotations

import os

from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["version"])


@router.get("/version")
def version() -> dict[str, str]:
    sha = os.environ.get("GIT_COMMIT_SHA") or os.environ.get("GIT_SHA") or "dev"
    return {"version": sha}
