@echo off
REM OpenCut — start local no Windows. Ver scripts\start-opencut.ps1
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-opencut.ps1" %*
endlocal
