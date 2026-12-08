# Logs (homologação / erros)

Logs persistentes **sanitizados** copiados para referência (sem `.env`, sem `GEMINI_API_KEY`, sem PAT/token, sem secrets). Runtime original em `%LOCALAPPDATA%\OpenCut\workspaces\<id>\logs\*.log` e `workspaces\<id>\logs\*.log`. UI `/app/logs`, API `/api/logs`, `GET /api/jobs`, `OpenCut.exe logs`.

- `errors/42e1aac5d0f1.log` — `kind=run`, faster-whisper `small`, VAD **`silero_vad_v6.onnx` NO_SUCHFILE** no `_MEI...` PyInstaller; `ONNXRuntimeError`. Fix `OpenCut.spec` empacota `faster_whisper/assets` + `OPENCUT_WHISPER_VAD` + fallback `vad_filter=False`. (rodada anterior; rebuild `OpenCut.exe`)
- `errors/b47a8ab57402.log` — `kind=run`, faster-whisper `small`/int8 em CPU, áudio de 1h49 (live). **Sem exceção**: o log para após `Detected language 'pt'` porque não há linha de progresso por segmento. Causa do "travamento": Windows entrou em modern standby repetidas vezes durante a transcrição (`Kernel-Power` 506/107, p.ex. 18:07 e 20:08 em 07/12), pausando o job; ~5h de relógio para ~30 min de compute (benchmark local: 3,6x tempo real). O `POST /api/jobs/{id}/cancel` marca o job como cancelado mas **não** interrompe a inferência in-process; após kill do processo, o passo permanece `running` no `project.json`.
- Não são projetos (`project.json`) nem mídia; `workspaces/` `.gitignore`.
