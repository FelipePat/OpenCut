"""Detecta momentos de ênfase no texto falado para punch-ins suaves.

Heurística puramente textual (densidade de palavras + pontuação), mapeada para a
linha do tempo editada (pós jump cut). Não depende de análise de áudio, então é
determinística e barata; o limite é que "ênfase" aqui significa fala rápida ou
pontuada, não energia acústica.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from core.utils.time_remap import remap_interval, timeline_duration


class WordLike(Protocol):
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class EmphasisWindow:
    start: float
    end: float
    score: float


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, float(value)))


def token_weight(text: str) -> float:
    """Peso simples: palavras longas, exclamativas ou gritadas contam mais."""
    token = (text or "").strip()
    if not token:
        return 0.0
    weight = 1.0
    if token.endswith(("!", "?")):
        weight += 1.5
    if len(token) >= 9:
        weight += 0.25
    letters = [char for char in token if char.isalpha()]
    if len(letters) >= 3 and all(char.isupper() for char in letters):
        weight += 0.5
    return weight


def emphasis_windows(
    words: Sequence[WordLike],
    *,
    clip_start: float,
    clip_end: float,
    kept_segments: Sequence[Any] | None = None,
    bin_s: float = 0.5,
    max_pulses: int = 6,
    min_gap_s: float = 2.5,
    pre_s: float = 0.35,
    post_s: float = 1.1,
) -> list[EmphasisWindow]:
    """Retorna janelas de ênfase (tempo da timeline editada), ordenadas e sem sobreposição."""
    if max_pulses <= 0 or clip_end <= clip_start:
        return []
    duration = timeline_duration(kept_segments, clip_end - clip_start)
    bin_s = max(0.1, float(bin_s))
    n_bins = max(1, int(math.ceil(duration / bin_s)))
    scores = [0.0] * n_bins

    for word in words:
        start = max(float(word.start), clip_start)
        end = min(float(word.end), clip_end)
        if end <= start:
            continue
        weight = token_weight(getattr(word, "text", ""))
        if weight <= 0:
            continue
        for mapped_start, mapped_end in remap_interval(
            start - clip_start, end - clip_start, kept_segments
        ):
            if mapped_end <= mapped_start:
                continue
            span = mapped_end - mapped_start
            first = max(0, int(mapped_start / bin_s))
            last = min(n_bins - 1, int(mapped_end / bin_s))
            for index in range(first, last + 1):
                bin_start = index * bin_s
                bin_end = bin_start + bin_s
                overlap = min(mapped_end, bin_end) - max(mapped_start, bin_start)
                if overlap > 0:
                    scores[index] += weight * overlap / span

    if not any(scores):
        return []
    # Suaviza para o pico refletir a vizinhança, não uma palavra isolada.
    smooth = [
        0.25 * scores[max(0, i - 1)] + 0.5 * scores[i] + 0.25 * scores[min(n_bins - 1, i + 1)]
        for i in range(n_bins)
    ]
    ranked = sorted(smooth, reverse=True)
    threshold = max(ranked[0] * 0.35, ranked[int(0.7 * (n_bins - 1))])
    peak = ranked[0]

    chosen: list[tuple[float, float]] = []
    for index in sorted(range(n_bins), key=lambda i: smooth[i], reverse=True):
        if smooth[index] < threshold or smooth[index] <= 0:
            continue
        center = (index + 0.5) * bin_s
        if any(abs(center - (start + end) / 2) < min_gap_s for start, end in chosen):
            continue
        chosen.append(
            (
                _clamp(center - pre_s, 0.0, duration),
                _clamp(center + post_s, 0.0, duration),
            )
        )
        if len(chosen) >= max_pulses:
            break

    # Ordena e funde janelas que se tocaram (evita zoom dobrado).
    merged: list[EmphasisWindow] = []
    for start, end in sorted(chosen):
        center = (start + end) / 2
        index = min(n_bins - 1, max(0, int(center / bin_s)))
        score = round(min(1.0, smooth[index] / peak) if peak else 0.0, 3)
        if merged and start <= merged[-1].end:
            previous = merged[-1]
            merged[-1] = EmphasisWindow(
                start=previous.start, end=max(previous.end, end), score=max(previous.score, score)
            )
            continue
        merged.append(EmphasisWindow(start=round(start, 3), end=round(end, 3), score=score))
    return merged
