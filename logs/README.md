# Logs (homologação / erros)

Logs persistentes **sanitizados** copiados para referência (sem `.env`, sem `GEMINI_API_KEY`, sem PAT/token, sem secrets). Runtime original em `%LOCALAPPDATA%\OpenCut\workspaces\<id>\logs\*.log` e `workspaces\<id>\logs\*.log`. UI `/app/logs`, API `/api/logs`, `GET /api/jobs`, `OpenCut.exe logs`.

- `errors/42e1aac5d0f1.log` — `kind=run`, faster-whisper `small`, VAD **`silero_vad_v6.onnx` NO_SUCHFILE** no `_MEI...` PyInstaller; `ONNXRuntimeError`. Fix `OpenCut.spec` empacota `faster_whisper/assets` + `OPENCUT_WHISPER_VAD` + fallback `vad_filter=False`. (rodada anterior; rebuild `OpenCut.exe`)
- Não são projetos (`project.json`) nem mídia; `workspaces/` `.gitignore`.
