from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from core.utils.paths import ensure_dir

logger = logging.getLogger(__name__)


@dataclass
class CropKeyframe:
    t: float  # seconds, clip-relative
    cx: float  # normalized center x [0,1]
    cy: float  # normalized center y [0,1]


class FaceTracker:
    """Single-speaker face tracker with smoothing and graceful fallback."""

    def detect_crop_path(
        self,
        source_video: str | Path,
        clip_start: float,
        clip_end: float,
        *,
        sample_fps: float = 2.0,
        smooth_window: int = 5,
    ) -> list[CropKeyframe] | None:
        """Return smoothed crop keyframes or None if detection unavailable/fails."""
        source_video = str(source_video)
        duration = max(0.0, clip_end - clip_start)
        if duration <= 0:
            return None

        samples = self._sample_frames(source_video, clip_start, clip_end, sample_fps=sample_fps)
        if not samples:
            return None

        detections: list[CropKeyframe] = []
        for t, frame in samples:
            center = self._detect_face_center(frame)
            if center is not None:
                cx, cy = center
                detections.append(CropKeyframe(t=t, cx=cx, cy=cy))

        if not detections:
            logger.info("FaceTracker: no faces detected; fallback to center crop")
            return None

        # Fill missing times by holding nearest detection and smooth
        filled = self._fill_to_timeline(detections, clip_duration=duration, sample_fps=sample_fps)
        smoothed = self._smooth(filled, window=max(1, int(smooth_window)))
        return smoothed

    def save_crop_path(self, keyframes: list[CropKeyframe], path: str | Path) -> str:
        path = Path(path)
        ensure_dir(path.parent)
        payload = {
            "version": 1,
            "mode": "single_speaker",
            "keyframes": [
                {"t": round(k.t, 3), "cx": round(k.cx, 5), "cy": round(k.cy, 5)} for k in keyframes
            ],
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(path)

    @staticmethod
    def load_crop_path(path: str | Path) -> list[CropKeyframe]:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        frames = data.get("keyframes", []) if isinstance(data, dict) else data
        out: list[CropKeyframe] = []
        for f in frames:
            try:
                out.append(
                    CropKeyframe(t=float(f["t"]), cx=float(f["cx"]), cy=float(f.get("cy", 0.5)))
                )
            except Exception:
                continue
        return out

    def _sample_frames(
        self, source_video: str, clip_start: float, clip_end: float, *, sample_fps: float
    ):
        """Yield (t_clip_relative, bgr_frame). Lazy imports cv2."""
        try:
            import cv2  # type: ignore
        except Exception as e:
            logger.info("FaceTracker: cv2 unavailable (%s); skipping auto-crop", e)
            return []

        cap = cv2.VideoCapture(source_video)
        if not cap.isOpened():
            logger.warning("FaceTracker: could not open video: %s", source_video)
            return []

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        fps = max(1.0, float(fps))
        step = max(1, int(round(fps / max(0.5, float(sample_fps)))))
        start_frame = max(0, int(round(clip_start * fps)))
        end_frame = max(start_frame, int(round(clip_end * fps)))

        samples = []
        frame_idx = start_frame
        cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        while frame_idx <= end_frame:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            t = (frame_idx / fps) - clip_start
            if 0 <= t <= (clip_end - clip_start):
                samples.append((t, frame))
            # skip frames
            for _ in range(step - 1):
                ok_skip = cap.grab()
                frame_idx += 1
                if not ok_skip:
                    break
            frame_idx += 1
        cap.release()
        return samples

    def _detect_face_center(self, frame) -> tuple[float, float] | None:
        h, w = frame.shape[:2]
        if h <= 0 or w <= 0:
            return None

        # Try MediaPipe first
        center = self._detect_mediapipe(frame, w, h)
        if center is not None:
            return center
        # Fallback to OpenCV Haar
        return self._detect_haar(frame, w, h)

    @staticmethod
    def _detect_mediapipe(frame, w: int, h: int) -> tuple[float, float] | None:
        try:
            import mediapipe as mp  # type: ignore
        except Exception:
            return None
        try:
            # Support mediapipe solutions API
            mp_fd = getattr(mp, "solutions", None)
            if mp_fd is None or not hasattr(mp_fd, "face_detection"):
                return None
            with mp_fd.face_detection.FaceDetection(
                model_selection=1, min_detection_confidence=0.5
            ) as fd:
                import cv2  # type: ignore

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                res = fd.process(rgb)
                dets = getattr(res, "detections", None) or []
                if not dets:
                    return None
                # pick largest detection
                best = None
                best_area = -1.0
                for d in dets:
                    bb = d.location_data.relative_bounding_box
                    area = float(bb.width) * float(bb.height)
                    if area > best_area:
                        best_area = area
                        best = bb
                if best is None:
                    return None
                cx = float(best.xmin + best.width / 2)
                cy = float(best.ymin + best.height / 2)
                return (min(1.0, max(0.0, cx)), min(1.0, max(0.0, cy)))
        except Exception as e:
            logger.debug("MediaPipe face detection failed: %s", e)
            return None

    @staticmethod
    def _detect_haar(frame, w: int, h: int) -> tuple[float, float] | None:
        try:
            import cv2  # type: ignore
        except Exception:
            return None
        try:
            cv2_data = getattr(cv2, "data", None)
            cascade_dir = getattr(cv2_data, "haarcascades", "") or ""
            cascade_path = str(cascade_dir) + "haarcascade_frontalface_default.xml"
            cascade = cv2.CascadeClassifier(cascade_path)
            if cascade.empty():
                return None
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
            )
            if len(faces) == 0:
                return None
            # largest face
            x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
            cx = (x + fw / 2) / w
            cy = (y + fh / 2) / h
            return (min(1.0, max(0.0, float(cx))), min(1.0, max(0.0, float(cy))))
        except Exception as e:
            logger.debug("Haar face detection failed: %s", e)
            return None

    @staticmethod
    def _fill_to_timeline(
        detections: list[CropKeyframe], clip_duration: float, sample_fps: float
    ) -> list[CropKeyframe]:
        if not detections:
            return []
        detections = sorted(detections, key=lambda k: k.t)
        # create a regular timeline
        step = 1.0 / max(0.5, float(sample_fps))
        times: list[float] = []
        t = 0.0
        while t < clip_duration:
            times.append(t)
            t += step
        if not times or times[-1] < clip_duration:
            times.append(clip_duration)

        filled: list[CropKeyframe] = []
        for t in times:
            # nearest detection
            nearest = min(detections, key=lambda d: abs(d.t - t))
            filled.append(CropKeyframe(t=t, cx=nearest.cx, cy=nearest.cy))
        return filled

    @staticmethod
    def _smooth(keyframes: list[CropKeyframe], window: int = 5) -> list[CropKeyframe]:
        if not keyframes:
            return []
        if window <= 1 or len(keyframes) <= 2:
            return keyframes
        half = window // 2
        smoothed: list[CropKeyframe] = []
        for i in range(len(keyframes)):
            lo = max(0, i - half)
            hi = min(len(keyframes), i + half + 1)
            chunk = keyframes[lo:hi]
            cx = sum(k.cx for k in chunk) / len(chunk)
            cy = sum(k.cy for k in chunk) / len(chunk)
            # clamp to safe range for crop center
            smoothed.append(
                CropKeyframe(t=keyframes[i].t, cx=min(1.0, max(0.0, cx)), cy=min(1.0, max(0.0, cy)))
            )
        return smoothed
