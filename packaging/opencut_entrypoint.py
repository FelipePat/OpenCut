"""OpenCut.exe — entrada PyInstaller/Nuitka one-file (Windows).

Sobe FastAPI + SPA + abre navegador; encerra limpo; `OpenCut.exe logs`.
Não embute FFmpeg/Whisper; não embute secrets; dados em %LOCALAPPDATA%\\OpenCut.
"""

from __future__ import annotations

import argparse
import atexit
import os
import shutil
import sys
import threading
import webbrowser
from pathlib import Path

HOST = "127.0.0.1"
PORT = int(os.environ.get("OPENCUT_PORT", "8000"))
BASE_URL = f"http://{HOST}:{PORT}"
APP_URL = f"{BASE_URL}/app"
LOGS_URL = f"{BASE_URL}/app/logs"

_cleanup_done = False


def _meipass() -> Path | None:
    mei = getattr(sys, "_MEIPASS", None)
    return Path(mei) if mei else None


def app_root() -> Path:
    """Raiz do bundle (PyInstaller _MEIPASS) ou repo."""
    mei = _meipass()
    if mei is not None:
        return mei
    # repo root: packaging/.. 
    return Path(__file__).resolve().parents[1]


def data_root() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "OpenCut"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else (Path.home() / ".local" / "share")) / "OpenCut"


def setup_environment() -> dict[str, str]:
    root = app_root()
    data = data_root()
    dirs = {
        "OPENCUT_DATA_DIR": str(data),
        "OPENCUT_WORKSPACES_DIR": str(data / "workspaces"),
        "OPENCUT_TEMP_DIR": str(data / "tmp"),
        "OPENCUT_WHISPER_MODEL_DIR": str(data / "models"),
        "OPENCUT_TEMPLATES_DIR": str(root / "templates"),
    }
    # `frontend/dist` empacotado
    frontend_dist = root / "frontend" / "dist"
    if frontend_dist.exists():
        os.environ["OPENCUT_FRONTEND_DIST"] = str(frontend_dist)
    for key, value in dirs.items():
        os.environ.setdefault(key, value)
    os.environ.setdefault("OPENCUT_MAX_CONCURRENT_JOBS", "1")

    for d in [data, data / "workspaces", data / "tmp", data / "models", data / "logs"]:
        d.mkdir(parents=True, exist_ok=True)

    # `.env`: NUNCA embute secrets; usa `.env.example`. Não sobrescreve `.env`. Não lê `.env`.
    env_target = data / ".env"
    env_example = root / ".env.example"
    if not env_target.exists() and env_example.exists():
        shutil.copyfile(env_example, env_target)
    # `.env` local na raiz não é criado nem lido por nós; pydantic pode carregar se existir.

    # `.env` pydantic `env_file=".env"` -> aponta p/ data .env via CWD
    os.chdir(data)
    return dirs


def check_ffmpeg() -> None:
    """FFmpeg/ffprobe externos; `/api/health` revalida. Não embutir no `.exe`."""
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    # layout WinGet comum
    if not ffmpeg:
        home = Path.home()
        for c in home.glob("AppData/Local/Microsoft/WinGet/Packages/*FFmpeg*/**/ffmpeg.exe"):
            ffmpeg = str(c)
            break
    if not ffmpeg or not ffprobe:
        sys.stderr.write(
            "Aviso: FFmpeg/ffprobe não encontrados no PATH. "
            "Instale `winget install Gyan.FFmpeg`. /api/health retorna 503.\n"
        )


def cleanup() -> None:
    global _cleanup_done
    if _cleanup_done:
        return
    _cleanup_done = True
    try:
        import urllib.request

        req = urllib.request.Request(f"{BASE_URL}/api/shutdown", data=b"{}", method="POST")
        req.add_header("Content-Type", "application/json")
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass
    try:
        from core.utils import process_registry

        process_registry.kill_all()
    except Exception:
        pass
    try:
        from web.jobs import get_job_manager

        get_job_manager().shutdown()
    except Exception:
        pass


def run_server(url_to_open: str) -> int:
    import uvicorn

    setup_environment()
    check_ffmpeg()
    atexit.register(cleanup)

    def _open() -> None:
        try:
            webbrowser.open(url_to_open)
        except Exception:
            pass

    threading.Timer(0.8, _open).start()
    try:
        uvicorn.run("web.app:app", host=HOST, port=PORT)
    finally:
        cleanup()
    return 0


def run_logs(args: argparse.Namespace) -> int:
    # `OpenCut.exe logs` — abre página de logs; `--print` lê arquivo sem servidor.
    if args.print_log:
        target = Path(args.print_log)
        if not target.is_absolute():
            base = data_root() / "workspaces"
            # `<project_id>/<job>.log` ou `<project_id>/logs/<job>.log`
            candidate = base / args.print_log
            candidate2 = base / args.print_log.replace("/", "\\")
            target = candidate if candidate.exists() else candidate2
        if not target.exists():
            sys.stderr.write(f"Log não encontrado: {target}\n")
            return 1
        sys.stdout.write(target.read_text(encoding="utf-8", errors="replace"))
        return 0

    if args.open_file:
        logs_dir = data_root() / "workspaces"
        if args.project_id:
            logs_dir = logs_dir / args.project_id / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(logs_dir))  # type: ignore[attr-defined]  # Windows
        return 0

    # `OpenCut.exe logs <project_id> <job>.log` -> imprime log específico sem servidor.
    if args.project_id and args.name:
        safe_name = Path(args.name).name
        if not safe_name.endswith(".log"):
            safe_name += ".log"
        target = data_root() / "workspaces" / Path(args.project_id).name / "logs" / safe_name
        if not target.exists():
            sys.stderr.write(f"Log não encontrado: {target}\n")
            return 1
        sys.stdout.write(target.read_text(encoding="utf-8", errors="replace"))
        return 0

    url = LOGS_URL
    if args.project_id:
        url = f"{LOGS_URL}?project_id={args.project_id}"
    return run_server(url)


def run_stop() -> int:
    try:
        import urllib.request

        req = urllib.request.Request(f"{BASE_URL}/api/shutdown", data=b"{}", method="POST")
        req.add_header("Content-Type", "application/json")
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass
    pid_file = data_root() / "opencut.pid"
    if pid_file.exists():
        try:
            pid = pid_file.read_text().strip()
            os.system(f"taskkill /F /T /PID {pid} >NUL 2>&1")
        except Exception:
            pass
        pid_file.unlink(missing_ok=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="OpenCut.exe", description="OpenCut local")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="Inicia OpenCut e abre /app")
    p_run.set_defaults(command="run")

    p_logs = sub.add_parser("logs", help="Abre página de logs /app/logs ou imprime log")
    p_logs.add_argument("project_id", nargs="?", default=None)
    p_logs.add_argument("name", nargs="?", default=None, help="Nome do log .log")
    p_logs.add_argument("--print", dest="print_log", default=None, help="Imprime log (sem servidor)")
    p_logs.add_argument("--open-file", action="store_true", help="Abre pasta de logs no Explorer")
    p_logs.set_defaults(command="logs")

    p_stop = sub.add_parser("stop", help="Encerra servidor limpo")
    p_stop.set_defaults(command="stop")

    args = parser.parse_args(argv)
    cmd = args.command or "run"

    # `OpenCut.exe logs` pode ser usado sem comando explícito `run`
    if cmd == "run":
        return run_server(APP_URL)
    if cmd == "logs":
        return run_logs(args)
    if cmd == "stop":
        return run_stop()
    return run_server(APP_URL)


if __name__ == "__main__":
    raise SystemExit(main())
