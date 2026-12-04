"""Rastreia subprocessos (FFmpeg/yt-dlp) por job e permite kill de process tree.

Sem processos órfãos em Ctrl+C / `/api/shutdown` / cancelamento de job.
"""

from __future__ import annotations

import contextvars
import logging
import os
import signal
import subprocess
import threading
from dataclasses import dataclass

logger = logging.getLogger(__name__)

_current_job_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "opencut_process_job", default=None
)


def set_current_job(job_id: str | None) -> contextvars.Token[str | None]:
    return _current_job_id.set(job_id)


def reset_current_job(token: contextvars.Token[str | None]) -> None:
    _current_job_id.reset(token)


def current_job_id() -> str | None:
    return _current_job_id.get()


@dataclass
class TrackedProcess:
    pid: int
    job_id: str | None
    command: tuple[str, ...]
    popen: subprocess.Popen[str]


_lock = threading.Lock()
_processes: dict[int, TrackedProcess] = {}


def register(popen: subprocess.Popen[str], command: list[str]) -> TrackedProcess:
    tracked = TrackedProcess(
        pid=popen.pid, job_id=current_job_id(), command=tuple(command), popen=popen
    )
    with _lock:
        _processes[popen.pid] = tracked
    return tracked


def unregister(pid: int) -> None:
    with _lock:
        _processes.pop(pid, None)


def active() -> list[TrackedProcess]:
    with _lock:
        return list(_processes.values())


def terminate_process_tree(pid: int, *, force: bool = True) -> None:
    """Mata processo + filhos. Windows: `taskkill /F /T`. POSIX: killpg."""
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                check=False,
            )
            return
        # POSIX: tentar grupo de processos (attrs ausentes no Windows-types; runtime ok)
        sigkill = getattr(signal, "SIGKILL", signal.SIGTERM)
        sig = sigkill if force else signal.SIGTERM
        killpg = getattr(os, "killpg", None)
        getpgid = getattr(os, "getpgid", None)
        try:
            if killpg is not None and getpgid is not None:
                killpg(getpgid(pid), sig)  # type: ignore[attr-defined]
            else:
                os.kill(pid, sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError, OSError):
                pass
    except Exception as exc:  # pragma: no cover - defensive
        logger.debug("terminate_process_tree(%s) falhou: %s", pid, exc)


def kill_job(job_id: str) -> int:
    """Mata todos os subprocessos ativos de um job. Retorna quantos."""
    killed = 0
    for proc in active():
        if proc.job_id == job_id:
            terminate_process_tree(proc.pid)
            unregister(proc.pid)
            killed += 1
    return killed


def kill_all() -> int:
    """Mata todos os subprocessos rastreados. Retorna quantos."""
    killed = 0
    for proc in active():
        terminate_process_tree(proc.pid)
        unregister(proc.pid)
        killed += 1
    return killed
