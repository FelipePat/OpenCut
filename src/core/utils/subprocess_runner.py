import subprocess
import sys
from dataclasses import dataclass

from core.utils import process_registry


@dataclass
class CommandResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str


def run_command(command: list[str], cwd: str | None = None) -> CommandResult:
    """Roda subprocesso rastreando-o (kill de process tree no cancel/shutdown).

    `cwd`, `text`, `capture_output` equivalentes ao `subprocess.run` anterior; `check=False`.
    """
    creationflags = 0
    start_new_session = False
    if sys.platform.startswith("win"):
        # novo grupo de processos -> taskkill /T pode matar filhos
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        start_new_session = True

    popen = subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=creationflags,
        start_new_session=start_new_session,
    )
    process_registry.register(popen, command)
    try:
        stdout, stderr = popen.communicate()
    except BaseException:
        process_registry.terminate_process_tree(popen.pid)
        try:
            popen.communicate(timeout=5)
        except Exception:
            pass
        raise
    finally:
        process_registry.unregister(popen.pid)

    return CommandResult(
        command=command,
        returncode=popen.returncode if popen.returncode is not None else -1,
        stdout=stdout or "",
        stderr=stderr or "",
    )
