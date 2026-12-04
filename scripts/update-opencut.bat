@echo off
REM Atualiza OpenCut via Git + rebuild sem sobrescrever dados. Ver scripts\update-opencut.ps1
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update-opencut.ps1" %*
endlocal
