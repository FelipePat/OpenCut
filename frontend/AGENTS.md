# Architecture
- Keep content routes thin and reusable UI under src/features/workspace; separation makes Python integration independent of presentation.
- Persist local state after hydration and mount forms after restoration; saved preferences must not be replaced by startup defaults.
- Integrate the unchanged Python engine through the typed optional window.openCutDesktop bridge; native file access and processing belong to the desktop host.
- Label demo processing and never report a simulated export as a real rendered video; offline engine states must be explicit.
- Bundle images and use system fonts; runtime must not depend on cloud or proprietary hosting services.
