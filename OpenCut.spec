# PyInstaller spec — OpenCut.exe one-file Windows (raiz do repo).
# Build: scripts\build-opencut-exe.ps1   (npm run build + pyinstaller OpenCut.spec)
# `.env` NÃO empacotado (secrets); bundle `.env.example`. FFmpeg/Whisper NÃO embutidos.
from pathlib import Path

ROOT = Path.cwd()

block_cipher = None

added_files = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "templates"), "templates"),
    (str(ROOT / "docs"), "docs"),
    (str(ROOT / ".env.example"), "."),
    (str(ROOT / "src" / "web" / "static"), "web/static"),
    (str(ROOT / "src" / "web" / "templates"), "web/templates"),
    # faster-whisper Silero VAD asset (PyInstaller `_MEI`); senão `silero_vad_v6.onnx` ausente.
    (
        str(ROOT / ".venv" / "Lib" / "site-packages" / "faster_whisper" / "assets"),
        "faster_whisper/assets",
    ),
]

a = Analysis(
    [str(ROOT / "packaging" / "opencut_entrypoint.py")],
    pathex=[str(ROOT / "src"), str(ROOT)],
    binaries=[],
    datas=added_files,
    hiddenimports=[
        "uvicorn",
        "fastapi",
        "web.app",
        "web.api",
        "web.jobs",
        "core",
        "faster_whisper",
        "yt_dlp",
        "httpx",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "PyQt5",
        "PySide2",
    ],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="OpenCut",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,  # se UPX disponível; senão false no build
    console=True,  # logs no console; página /app/logs p/ análise
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# Saída na pasta raiz (distpath raiz). `scripts\build-opencut-exe.ps1` usa `--distpath .`.
