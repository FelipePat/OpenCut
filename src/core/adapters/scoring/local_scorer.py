"""Heurísticas locais e determinísticas para pré-seleção de janelas de corte."""

from __future__ import annotations

import re

from core.domain.heuristics import HeuristicSignals, HeuristicWindow
from core.domain.transcript import Transcript, TranscriptSegment, WordTimestamp

WEIGHTS = {
    "speech_density": 0.30,
    "hook_strength": 0.20,
    "hook_density": 0.15,
    "completeness": 0.20,
    "duration_fit": 0.10,
    "silence_penalty": 0.05,
}

HOOK_TERMS = (
    "por que",
    "porque",
    "olha",
    "olhe",
    "veja",
    "nunca",
    "primeiro",
    "último",
    "segredo",
    "como",
    "quanto",
    "qual",
    "quem",
    "quando",
    "melhor",
    "pior",
    "grátis",
    "why",
    "how",
    "what",
    "never",
    "first",
    "secret",
)

HOOK_DENSITY_CLAIMS = (
    "nunca",
    "sempre",
    "todo mundo",
    "ninguém",
    "maior",
    "melhor",
    "pior",
    "segredo",
    "verdade",
    "erro",
    "porque",
    "por que",
    "descobri",
    "aprendi",
    "revelou",
    "ninguem",
    "todo mundo",
)

HOOK_DENSITY_IMPERATIVES = (
    "olha",
    "olhe",
    "veja",
    "escuta",
    "escute",
    "imagina",
    "imagine",
    "pare",
    "faça",
    "faca",
    "tente",
    "presta atenção",
)

HOOK_DENSITY_ENUMERATION = (
    "primeiro",
    "segundo",
    "terceiro",
    "passo 1",
    "passo 2",
    "passo 3",
    "número 1",
    "numero 1",
)

HOOK_DENSITY_SECOND_PERSON = (
    "você",
    "vocês",
    "seu",
    "sua",
    "voces",
)

NUMBER_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")


def _clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, float(value)))


def _words_in_window(words: list[WordTimestamp], start: float, end: float) -> list[WordTimestamp]:
    return sorted(
        (w for w in words if w.end > start and w.start < end),
        key=lambda w: w.start,
    )


def _segments_in_window(
    segments: list[TranscriptSegment], start: float, end: float
) -> list[TranscriptSegment]:
    return [s for s in segments if s.end > start and s.start < end]


def _word_count(words: list[WordTimestamp], segments: list[TranscriptSegment]) -> int:
    if words:
        return len(words)
    return sum(len(segment.text.split()) for segment in segments)


def _speech_density(
    words: list[WordTimestamp], segments: list[TranscriptSegment], duration: float
) -> float:
    """Mapeia ~3 palavras/segundo para 100."""
    count = _word_count(words, segments)
    per_second = count / max(duration, 1.0)
    return round(_clamp(per_second / 3.0 * 100.0), 2)


def _hook_text(words: list[WordTimestamp], segments: list[TranscriptSegment], start: float) -> str:
    hook_parts = [w.text for w in words if w.start < start + 5.0]
    if segments:
        hook_parts.append(segments[0].text[:160])
    return " ".join(hook_parts)


def _hook_strength(
    words: list[WordTimestamp], segments: list[TranscriptSegment], start: float
) -> float:
    hook_text = _hook_text(words, segments, start)
    lowered = hook_text.lower()
    hits = sum(1 for term in HOOK_TERMS if term in lowered)
    score = hits * 30.0 + (25.0 if "?" in hook_text else 0.0)
    return round(_clamp(score), 2)


def _hook_density(
    words: list[WordTimestamp], segments: list[TranscriptSegment], start: float
) -> float:
    """Densidade de ganchos nos primeiros 5s (números, claims, CTA, enumeração)."""
    hook_text = _hook_text(words, segments, start)
    lowered = hook_text.casefold()
    score = min(3, len(NUMBER_RE.findall(hook_text))) * 10.0
    if "?" in hook_text:
        score += 15.0
    for group in (
        HOOK_DENSITY_CLAIMS,
        HOOK_DENSITY_IMPERATIVES,
        HOOK_DENSITY_ENUMERATION,
        HOOK_DENSITY_SECOND_PERSON,
    ):
        score += min(2, sum(1 for term in group if term in lowered)) * 8.0
    if segments:
        first = segments[0].text.strip()
        if len(first.split()) >= 6 and first.endswith((".", "!", "?")):
            score += 10.0
    return round(_clamp(score), 2)


def _completeness(segments: list[TranscriptSegment], start: float, end: float) -> float:
    if not segments:
        return 50.0
    first = segments[:3]
    last = segments[-3:]
    start_ok = any(abs(segment.start - start) <= 0.6 for segment in first)
    end_ok = any(abs(segment.end - end) <= 0.6 for segment in last)
    punctuated = any(segment.text.rstrip().endswith((".", "!", "?")) for segment in last)
    score = (40.0 if start_ok else 0.0) + (40.0 if end_ok else 0.0) + (20.0 if punctuated else 0.0)
    return round(_clamp(score), 2)


def _duration_fit(duration: float) -> float:
    """Prefere janelas de 25–60s; penaliza janelas curtas (<25s) e até 75s."""
    if duration < 25.0:
        # Penalização explícita para janelas curtas (Fase 2.5): no máximo 60 no limiar.
        return round(_clamp(duration / 25.0 * 60.0), 2)
    if duration > 60.0:
        return round(_clamp(100.0 - (duration - 60.0) * 2.0), 2)
    return 100.0


def _silence_penalty(
    words: list[WordTimestamp], start: float, end: float, duration: float
) -> float:
    if len(words) < 2:
        return 0.0
    gap_total = 0.0
    for previous, current in zip(words, words[1:], strict=False):
        gap = current.start - previous.end
        if gap > 0.7:
            gap_total += gap
    return round(_clamp(gap_total / max(duration, 1.0) * 150.0), 2)


def _reason(signals: HeuristicSignals) -> str:
    labels = {
        "speech_density": "densidade de fala",
        "hook_strength": "hook inicial",
        "hook_density": "densidade de ganchos",
        "completeness": "limites naturais",
        "duration_fit": "duração ideal",
    }
    strongest = max(labels, key=lambda key: getattr(signals, key))
    return f"Destaque local: {labels[strongest]}"


def build_windows(
    transcript: Transcript,
    min_clip_s: float,
    max_clip_s: float,
    *,
    max_windows: int = 400,
) -> list[tuple[float, float]]:
    """Gera janelas alinhadas a limites de segmentos, dentro dos limites de duração."""
    segments = [segment for segment in transcript.segments if segment.end > segment.start]
    boundaries = sorted(
        {round(value, 3) for segment in segments for value in (segment.start, segment.end)}
    )
    if len(boundaries) < 2:
        return []

    windows: list[tuple[float, float]] = []
    seen: set[tuple[float, float]] = set()
    for index, start in enumerate(boundaries):
        for end in boundaries[index + 1 :]:
            duration = end - start
            if duration < min_clip_s:
                continue
            if duration > max_clip_s:
                break
            key = (start, end)
            if key not in seen:
                seen.add(key)
                windows.append(key)

    if len(windows) > max_windows:
        stride = len(windows) // max_windows + 1
        windows = windows[::stride][:max_windows]
    return windows


def score_windows(
    transcript: Transcript,
    min_clip_s: float,
    max_clip_s: float,
    *,
    max_windows: int = 400,
) -> list[HeuristicWindow]:
    """Pontua janelas candidatas usando apenas a transcrição."""
    words = [w for w in transcript.words if w.end > w.start]
    segments = [s for s in transcript.segments if s.end > s.start]

    scored: list[HeuristicWindow] = []
    for start, end in build_windows(transcript, min_clip_s, max_clip_s, max_windows=max_windows):
        duration = end - start
        window_words = _words_in_window(words, start, end)
        window_segments = _segments_in_window(segments, start, end)
        if not window_words and not window_segments:
            continue

        signals = HeuristicSignals(
            speech_density=_speech_density(window_words, window_segments, duration),
            hook_strength=_hook_strength(window_words, window_segments, start),
            hook_density=_hook_density(window_words, window_segments, start),
            completeness=_completeness(window_segments, start, end),
            duration_fit=_duration_fit(duration),
            silence_penalty=_silence_penalty(window_words, start, end, duration),
        )
        local_score = round(
            sum(getattr(signals, key) * weight for key, weight in WEIGHTS.items()), 2
        )
        scored.append(
            HeuristicWindow(
                start=start,
                end=end,
                duration=round(duration, 3),
                local_score=round(_clamp(local_score), 2),
                signals=signals,
                reason=_reason(signals),
            )
        )

    scored.sort(key=lambda window: (window.local_score, window.signals.duration_fit), reverse=True)
    return scored
