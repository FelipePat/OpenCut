"""Reproduce the local homologation gate without opening the UI.

Usage:
    uv run python scripts/homologate.py
    uv run python scripts/homologate.py --skip-frontend
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def run(command: list[str], *, cwd: Path = ROOT) -> None:
    executable = shutil.which(command[0]) or command[0]
    resolved = [executable, *command[1:]]
    print(f"\n$ {' '.join(command)}", flush=True)
    subprocess.run(resolved, cwd=cwd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the OpenCut homologation gate.")
    parser.add_argument("--skip-python", action="store_true", help="Skip Python checks.")
    parser.add_argument("--skip-frontend", action="store_true", help="Skip frontend checks.")
    parser.add_argument(
        "--skip-ffmpeg-check",
        action="store_true",
        help="Do not warn when ffmpeg/ffprobe are missing from PATH.",
    )
    args = parser.parse_args()

    if not args.skip_ffmpeg_check:
        missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
        if missing:
            print(
                "AVISO: "
                + ", ".join(missing)
                + " não encontrado(s) no PATH. Testes de saúde/FFmpeg podem falhar.",
                file=sys.stderr,
            )

    try:
        if not args.skip_python:
            run(["uv", "run", "ruff", "format", "--check", "src", "tests"])
            run(["uv", "run", "ruff", "check", "src", "tests"])
            run(["uv", "run", "mypy"])
            run(["uv", "run", "pytest", "-q", "--tb=short"])

        if not args.skip_frontend:
            run(["npm", "run", "routes"], cwd=FRONTEND)
            run(["npm", "test"], cwd=FRONTEND)
            run(["npm", "run", "typecheck"], cwd=FRONTEND)
            run(["npm", "run", "build"], cwd=FRONTEND)
    except subprocess.CalledProcessError as exc:
        print(f"\nHomologação falhou (exit {exc.returncode}).", file=sys.stderr)
        return exc.returncode

    print("\nHomologação concluída.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
