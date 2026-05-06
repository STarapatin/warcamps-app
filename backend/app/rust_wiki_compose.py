"""Запуск команд внутри сервиса `web` через Docker Compose (локальная связка repo + сокет)."""

from __future__ import annotations

import subprocess
from pathlib import Path


def compose_exec_web_shell(
    workspace: Path,
    compose_project: str,
    shell_cmd: str,
    *,
    timeout_sec: float,
) -> subprocess.CompletedProcess[str]:
    if not workspace.is_dir():
        msg = f"RUST_WIKI_WORKSPACE_ROOT не каталог: {workspace}"
        raise FileNotFoundError(msg)
    main = workspace / "compose.yaml"
    if not main.is_file():
        msg = f"Не найден {main}"
        raise FileNotFoundError(msg)
    cmd = [
        "docker",
        "compose",
        "--project-directory",
        str(workspace),
        "-p",
        compose_project,
        "-f",
        str(main),
    ]
    dev = workspace / "compose.dev.yaml"
    if dev.is_file():
        cmd.extend(["-f", str(dev)])
    cmd.extend(["exec", "-T", "web", "sh", "-lc", shell_cmd])
    return subprocess.run(
        cmd,
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=timeout_sec,
    )
