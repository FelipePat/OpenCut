@echo off
REM Encerra OpenCut limpo sem órfãos. Ver scripts\stop-opencut.ps1
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop-opencut.ps1" %*
endlocal
