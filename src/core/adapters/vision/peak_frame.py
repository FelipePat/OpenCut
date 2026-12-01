"""Detecção de pico visual para ancorar o início do corte."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

MIN_FILE_BYTES = 1024


@dataclass
class PeakSample:
    t: float
    motion: float = 0.0
    face: float = 0.0
    brightness: float = 0.5


@dataclass
class PeakFrameResult:
    peak_t: float
    score: float
    has_face: bool
    motion: float
    original_start: float
    search_start: float
    search_end: float


def _clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, float(value)))


def choose_peak(
    samples: list[PeakSample],
    *,
    original_start: float,
    search_start: float,
    search_end: float,
    min_score: float = 10.0,
) -> PeakFrameResult | None:
    """Escolhe a amostra com mais rosto/movimento dentro da janela de busca."""
    best: PeakSample | None = None
    best_score = -1.0
    for sample in samples:
        if not (search_start <= sample.t <= search_end):
            continue
        brightness_penalty = max(0.0, abs(sample.brightness - 0.5) - 0.4) * 40.0
        score = _clamp(sample.face) * 55.0 + _clamp(sample.motion) * 45.0 - brightness_penalty
        if score > best_score:
            best = sample
            best_score = score

    if best is None or best_score < min_score:
        return None

    return PeakFrameResult(
        peak_t=round(best.t, 3),
        score=round(best_score, 2),
        has_face=best.face > 0.05,
        motion=round(_clamp(best.motion), 3),
        original_start=round(original_start, 3),
        search_start=round(search_start, 3),
        search_end=round(search_end, 3),
    )


class PeakFrameDetector:
    """Amostra quadros e escolhe um pico visual; degrada para None."""

    def detect(
        self,
        source_video: str | Path,
        clip_start: float,
        clip_end: float,
        *,
        min_clip_s: float = 20.0,
        search_s: float = 3.0,
        sample_fps: float = 4.0,
    ) -> PeakFrameResult | None:
        path = Path(source_video)
        try:
            if not path.exists() or path.stat().st_size < MIN_FILE_BYTES:
                return None
        except OSError:
            return None

        search_start = max(0.0, float(clip_start))
        search_end = min(float(clip_end) - float(min_clip_s), search_start + float(search_s))
        if search_end <= search_start + 0.1:
            return None

        samples = self._sample_frames(
            str(path),
            search_start,
            search_end,
            sample_fps=sample_fps,
        )
        if not samples:
            return None
        return choose_peak(
            samples,
            original_start=clip_start,
            search_start=search_start,
            search_end=search_end,
        )

    def _sample_frames(
        self,
        source_video: str,
        start_s: float,
        end_s: float,
        *,
        sample_fps: float,
    ) -> list[PeakSample]:
        try:
            import cv2  # type: ignore
        except Exception as exc:
            logger.info("PeakFrameDetector: cv2 indisponível (%s)", exc)
            return []

        cap = cv2.VideoCapture(source_video)
        if not cap.isOpened():
            logger.debug("PeakFrameDetector: não foi possível abrir %s", source_video)
            return []

        samples: list[PeakSample] = []
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            fps = max(1.0, fps)
            step = max(1, int(round(fps / max(0.5, float(sample_fps)))))
            start_frame = max(0, int(round(start_s * fps)))
            end_frame = max(start_frame, int(round(end_s * fps)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            cascade = self._load_cascade(cv2)
            previous_gray: Any = None
            frame_idx = start_frame
            while frame_idx <= end_frame:
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                sample = self._analyse_frame(
                    cv2,
                    frame,
                    t=(frame_idx / fps),
                    previous_gray=previous_gray,
                    cascade=cascade,
                )
                previous_gray = sample[1]
                samples.append(sample[0])
                for _ in range(step - 1):
                    ok_skip = cap.grab()
                    frame_idx += 1
                    if not ok_skip:
                        break
                frame_idx += 1
        finally:
            cap.release()
        return samples

    @staticmethod
    def _load_cascade(cv2: Any) -> Any:
        try:
            cascade_dir = getattr(getattr(cv2, "data", None), "haarcascades", "") or ""
            cascade = cv2.CascadeClassifier(
                str(cascade_dir) + "haarcascade_frontalface_default.xml"
            )
            return None if cascade.empty() else cascade
        except Exception as exc:
            logger.debug("PeakFrameDetector: Haar indisponível (%s)", exc)
            return None

    @staticmethod
    def _analyse_frame(
        cv2: Any,
        frame: Any,
        *,
        t: float,
        previous_gray: Any,
        cascade: Any,
    ) -> tuple[PeakSample, Any]:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape[:2]
        brightness = float(gray.mean()) / 255.0 if height and width else 0.5

        motion = 0.0
        if previous_gray is not None:
            motion = min(1.0, float(cv2.absdiff(gray, previous_gray).mean()) / 32.0)

        face = 0.0
        if cascade is not None and height and width:
            try:
                faces = cascade.detectMultiScale(
                    gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
                )
                if len(faces):
                    area = max(int(fw) * int(fh) for _, _, fw, fh in faces)
                    face = min(1.0, (area / float(width * height)) / 0.08)
            except Exception as exc:
                logger.debug("PeakFrameDetector: falha no Haar (%s)", exc)

        return (
            PeakSample(t=round(t, 3), motion=motion, face=face, brightness=brightness),
            gray,
        )
