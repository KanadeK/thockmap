"""Offline per-key acoustic consistency maps for controlled keyboard recordings."""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import math
import statistics
import struct
import sys
import wave
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

__version__ = "0.1.0"


class ThockMapError(Exception):
    """A diagnosed user-input or filesystem boundary failure."""


@dataclass(frozen=True, slots=True)
class LayoutKey:
    key_id: str
    label: str
    x: float
    y: float
    width: float
    height: float
    group: str


@dataclass(frozen=True, slots=True)
class Layout:
    name: str
    capture_order: tuple[str, ...]
    keys: tuple[LayoutKey, ...]


@dataclass(frozen=True, slots=True)
class AudioData:
    sample_rate: int
    channels: int
    samples: tuple[float, ...]
    clipped_fraction: float

    @property
    def duration_seconds(self) -> float:
        return len(self.samples) / self.sample_rate


@dataclass(frozen=True, slots=True)
class KeyMetrics:
    key_id: str
    label: str
    group: str
    x: float
    y: float
    width: float
    height: float
    onset_seconds: float
    peak_dbfs: float
    rms_dbfs: float
    spectral_centroid_hz: float
    dominant_frequency_hz: float
    decay_ms: float | None
    loudness_delta_db: float
    centroid_delta_percent: float
    decay_delta_percent: float | None
    deviation_score: float
    flags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class AnalysisReport:
    recording_name: str
    sample_rate: int
    channels: int
    duration_seconds: float
    noise_floor_dbfs: float
    onset_threshold_dbfs: float
    layout: Layout
    onsets_seconds: tuple[float, ...]
    keys: tuple[KeyMetrics, ...]


@dataclass(frozen=True, slots=True)
class ComparisonKey:
    key_id: str
    label: str
    group: str
    x: float
    y: float
    width: float
    height: float
    loudness_delta_change_db: float
    centroid_delta_change_percent: float
    decay_delta_change_percent: float | None
    change_score: float


@dataclass(frozen=True, slots=True)
class ComparisonReport:
    baseline_name: str
    candidate_name: str
    layout: Layout
    keys: tuple[ComparisonKey, ...]


@dataclass(frozen=True, slots=True)
class _Detection:
    onsets: tuple[int, ...]
    noise_rms: float
    threshold_rms: float


@dataclass(frozen=True, slots=True)
class _RawMetrics:
    key: LayoutKey
    onset_seconds: float
    peak_dbfs: float
    rms_dbfs: float
    spectral_centroid_hz: float
    dominant_frequency_hz: float
    decay_ms: float | None


def _as_object(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ThockMapError(f"{context} must be a JSON object")
    return cast(dict[str, object], value)


def _as_list(value: object, context: str) -> list[object]:
    if not isinstance(value, list):
        raise ThockMapError(f"{context} must be a JSON array")
    return cast(list[object], value)


def _required_string(payload: dict[str, object], field: str, context: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ThockMapError(f"{context}.{field} must be a non-empty string")
    return value


def _required_number(payload: dict[str, object], field: str, context: str) -> float:
    value = payload.get(field)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThockMapError(f"{context}.{field} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise ThockMapError(f"{context}.{field} must be a finite number")
    return number


def _read_json_object(path: Path, context: str) -> dict[str, object]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ThockMapError(f"cannot read {context} '{path}': {exc}") from exc
    try:
        value: object = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ThockMapError(
            f"{context} '{path}' is not valid JSON at line {exc.lineno}, column {exc.colno}"
        ) from exc
    return _as_object(value, context)


def _parse_layout(payload: dict[str, object], context: str) -> Layout:
    schema_version = payload.get("schema_version")
    if schema_version != 1:
        raise ThockMapError(f"{context}.schema_version must be 1")
    name = _required_string(payload, "name", context)
    raw_keys = _as_list(payload.get("keys"), f"{context}.keys")
    if not raw_keys:
        raise ThockMapError(f"{context}.keys must contain at least one key")

    keys: list[LayoutKey] = []
    ids: list[str] = []
    for index, raw_key in enumerate(raw_keys):
        key_context = f"{context}.keys[{index}]"
        item = _as_object(raw_key, key_context)
        key_id = _required_string(item, "id", key_context)
        width = _required_number(item, "w", key_context)
        height = _required_number(item, "h", key_context)
        if width <= 0 or height <= 0:
            raise ThockMapError(f"{key_context}.w and .h must be positive")
        keys.append(
            LayoutKey(
                key_id=key_id,
                label=_required_string(item, "label", key_context),
                x=_required_number(item, "x", key_context),
                y=_required_number(item, "y", key_context),
                width=width,
                height=height,
                group=_required_string(item, "group", key_context),
            )
        )
        ids.append(key_id)

    if len(set(ids)) != len(ids):
        raise ThockMapError(f"{context}.keys ids must be unique")

    raw_order = _as_list(payload.get("capture_order"), f"{context}.capture_order")
    if not all(isinstance(value, str) for value in raw_order):
        raise ThockMapError(f"{context}.capture_order must contain only key ids")
    capture_order = tuple(cast(str, value) for value in raw_order)
    if len(capture_order) != len(ids) or set(capture_order) != set(ids):
        raise ThockMapError("capture_order must contain every key id exactly once")
    return Layout(name=name, capture_order=capture_order, keys=tuple(keys))


def load_layout(path: Path | str) -> Layout:
    """Load and validate a physical-key layout JSON file."""

    layout_path = Path(path)
    return _parse_layout(_read_json_object(layout_path, "layout"), "layout")


def read_wav(path: Path | str) -> AudioData:
    """Read an uncompressed 16-bit PCM WAV and mix it to mono."""

    wav_path = Path(path)
    try:
        with wave.open(str(wav_path), "rb") as source:
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            sample_rate = source.getframerate()
            frame_count = source.getnframes()
            compression = source.getcomptype()
            raw = source.readframes(frame_count)
    except (OSError, EOFError, wave.Error) as exc:
        raise ThockMapError(f"recording '{wav_path}' must be a valid RIFF/WAVE file") from exc

    if compression != "NONE" or sample_width != 2:
        raise ThockMapError("recording must use uncompressed 16-bit PCM WAV")
    if channels not in (1, 2):
        raise ThockMapError("recording must have one or two channels")
    if sample_rate < 8_000:
        raise ThockMapError("recording sample rate must be at least 8000 Hz")
    if frame_count == 0:
        raise ThockMapError("recording is silent")
    expected_bytes = frame_count * channels * sample_width
    if len(raw) != expected_bytes:
        raise ThockMapError("recording contains truncated PCM data")

    try:
        decoded = cast(tuple[int, ...], struct.unpack(f"<{frame_count * channels}h", raw))
    except struct.error as exc:
        raise ThockMapError("recording contains malformed PCM data") from exc
    clipped = sum(abs(sample) >= 32767 for sample in decoded) / len(decoded)
    if channels == 1:
        mono = tuple(sample / 32768.0 for sample in decoded)
    else:
        mono = tuple(
            (decoded[index] + decoded[index + 1]) / 65536.0 for index in range(0, len(decoded), 2)
        )
    return AudioData(
        sample_rate=sample_rate,
        channels=channels,
        samples=mono,
        clipped_fraction=clipped,
    )


def _rms(samples: Sequence[float]) -> float:
    return math.sqrt(math.fsum(sample * sample for sample in samples) / len(samples))


def _dbfs(amplitude: float) -> float:
    return 20.0 * math.log10(max(amplitude, 1e-12))


def _detect_onsets(audio: AudioData, required_hits: int) -> _Detection:
    if audio.duration_seconds < 1.0:
        raise ThockMapError("recording must include a 500 ms quiet lead-in and separated hits")
    peak = max(abs(sample) for sample in audio.samples)
    if peak < 0.005:
        raise ThockMapError("recording is silent")
    if audio.clipped_fraction > 0.001:
        raise ThockMapError(
            f"recording is clipped ({audio.clipped_fraction * 100:.2f}% full-scale samples)"
        )

    lead_count = round(audio.sample_rate * 0.5)
    noise_rms = _rms(audio.samples[:lead_count])
    if noise_rms >= 0.03:
        raise ThockMapError(
            f"lead-in noise is too high ({_dbfs(noise_rms):.1f} dBFS); reduce room noise or gain"
        )

    frame_size = max(1, audio.sample_rate // 100)
    threshold = max(0.015, noise_rms * 6.0)
    release = threshold * 0.5
    onsets: list[int] = []
    active = False
    quiet_frames = 0
    minimum_gap = round(audio.sample_rate * 0.18)
    for start in range(0, len(audio.samples) - frame_size + 1, frame_size):
        energy = _rms(audio.samples[start : start + frame_size])
        if not active and energy >= threshold:
            if not onsets or start - onsets[-1] >= minimum_gap:
                onsets.append(start)
            active = True
            quiet_frames = 0
        elif active and energy < release:
            quiet_frames += 1
            if quiet_frames >= 2:
                active = False
        elif active:
            quiet_frames = 0

    if not onsets:
        raise ThockMapError("recording is silent or every hit is below the detection threshold")
    if len(onsets) != required_hits:
        raise ThockMapError(f"detected {len(onsets)} hits; layout requires {required_hits}")
    return _Detection(onsets=tuple(onsets), noise_rms=noise_rms, threshold_rms=threshold)


def _fft(values: list[complex]) -> None:
    size = len(values)
    reverse = 0
    for index in range(1, size):
        bit = size >> 1
        while reverse & bit:
            reverse ^= bit
            bit >>= 1
        reverse ^= bit
        if index < reverse:
            values[index], values[reverse] = values[reverse], values[index]

    length = 2
    while length <= size:
        angle = -2.0 * math.pi / length
        step = complex(math.cos(angle), math.sin(angle))
        half = length // 2
        for start in range(0, size, length):
            factor = 1.0 + 0.0j
            for offset in range(half):
                even = values[start + offset]
                odd = values[start + offset + half] * factor
                values[start + offset] = even + odd
                values[start + offset + half] = even - odd
                factor *= step
        length <<= 1


def _frequency_metrics(samples: Sequence[float], sample_rate: int) -> tuple[float, float]:
    usable = min(4096, len(samples))
    size = 1 << (usable.bit_length() - 1)
    if size < 256:
        raise ThockMapError("detected hits are too short to measure")
    windowed = [
        complex(samples[index] * (0.5 - 0.5 * math.cos(2 * math.pi * index / (size - 1))))
        for index in range(size)
    ]
    _fft(windowed)
    powers = [abs(windowed[index]) ** 2 for index in range(1, size // 2 + 1)]
    total_power = math.fsum(powers)
    if total_power <= 1e-18:
        raise ThockMapError("detected hit has no measurable spectral energy")
    bin_width = sample_rate / size
    dominant_index = max(range(len(powers)), key=powers.__getitem__) + 1
    centroid = math.fsum((index + 1) * bin_width * power for index, power in enumerate(powers))
    return centroid / total_power, dominant_index * bin_width


def _decay_ms(samples: Sequence[float], sample_rate: int) -> float | None:
    frame_size = max(1, sample_rate // 100)
    frames = [
        _rms(samples[start : start + frame_size])
        for start in range(0, len(samples) - frame_size + 1, frame_size)
    ]
    if len(frames) < 4:
        return None
    peak_index = max(range(len(frames)), key=frames.__getitem__)
    target = frames[peak_index] / 10.0
    for index in range(peak_index + 1, len(frames) - 2):
        if max(frames[index : index + 3]) <= target:
            return (index - peak_index) * frame_size * 1000.0 / sample_rate
    return None


def _measure_hits(audio: AudioData, layout: Layout, onsets: tuple[int, ...]) -> list[_RawMetrics]:
    keys_by_id = {key.key_id: key for key in layout.keys}
    measured: list[_RawMetrics] = []
    for index, (key_id, onset) in enumerate(zip(layout.capture_order, onsets, strict=True)):
        maximum_end = onset + round(audio.sample_rate * 0.32)
        if index + 1 < len(onsets):
            maximum_end = min(maximum_end, onsets[index + 1] - round(audio.sample_rate * 0.05))
        end = min(len(audio.samples), maximum_end)
        segment = audio.samples[onset:end]
        early_end = min(len(segment), round(audio.sample_rate * 0.08))
        peak = max(abs(sample) for sample in segment)
        centroid, dominant = _frequency_metrics(segment, audio.sample_rate)
        measured.append(
            _RawMetrics(
                key=keys_by_id[key_id],
                onset_seconds=onset / audio.sample_rate,
                peak_dbfs=_dbfs(peak),
                rms_dbfs=_dbfs(_rms(segment[:early_end])),
                spectral_centroid_hz=centroid,
                dominant_frequency_hz=dominant,
                decay_ms=_decay_ms(segment, audio.sample_rate),
            )
        )
    return measured


def _group_medians(measured: Sequence[_RawMetrics], attribute: str) -> dict[str, float]:
    groups: dict[str, list[float]] = {}
    for item in measured:
        value = getattr(item, attribute)
        if value is not None:
            groups.setdefault(item.key.group, []).append(cast(float, value))
    return {group: float(statistics.median(values)) for group, values in groups.items()}


def _normalize_metrics(measured: Sequence[_RawMetrics]) -> tuple[KeyMetrics, ...]:
    peak_medians = _group_medians(measured, "peak_dbfs")
    centroid_medians = _group_medians(measured, "spectral_centroid_hz")
    decay_medians = _group_medians(measured, "decay_ms")
    normalized: list[KeyMetrics] = []
    for item in measured:
        group = item.key.group
        loudness_delta = item.peak_dbfs - peak_medians[group]
        centroid_delta = (
            (item.spectral_centroid_hz - centroid_medians[group]) / centroid_medians[group] * 100.0
        )
        decay_median = decay_medians.get(group)
        decay_delta = (
            None
            if item.decay_ms is None or decay_median is None
            else (item.decay_ms - decay_median) / decay_median * 100.0
        )
        components = [abs(loudness_delta) / 6.0, abs(centroid_delta) / 50.0]
        if decay_delta is not None:
            components.append(abs(decay_delta) / 80.0)
        score = min(100.0, statistics.fmean(components) * 100.0)
        flags: list[str] = []
        if abs(loudness_delta) >= 4.0:
            flags.append("loudness")
        if abs(centroid_delta) >= 30.0:
            flags.append("spectrum")
        if decay_delta is not None and abs(decay_delta) >= 50.0:
            flags.append("decay")
        normalized.append(
            KeyMetrics(
                key_id=item.key.key_id,
                label=item.key.label,
                group=group,
                x=item.key.x,
                y=item.key.y,
                width=item.key.width,
                height=item.key.height,
                onset_seconds=item.onset_seconds,
                peak_dbfs=item.peak_dbfs,
                rms_dbfs=item.rms_dbfs,
                spectral_centroid_hz=item.spectral_centroid_hz,
                dominant_frequency_hz=item.dominant_frequency_hz,
                decay_ms=item.decay_ms,
                loudness_delta_db=loudness_delta,
                centroid_delta_percent=centroid_delta,
                decay_delta_percent=decay_delta,
                deviation_score=score,
                flags=tuple(flags),
            )
        )
    return tuple(normalized)


def analyze(recording: Path | str, layout: Layout) -> AnalysisReport:
    """Analyze a controlled recording against a validated layout."""

    recording_path = Path(recording)
    audio = read_wav(recording_path)
    detection = _detect_onsets(audio, len(layout.capture_order))
    raw = _measure_hits(audio, layout, detection.onsets)
    return AnalysisReport(
        recording_name=recording_path.name,
        sample_rate=audio.sample_rate,
        channels=audio.channels,
        duration_seconds=audio.duration_seconds,
        noise_floor_dbfs=_dbfs(detection.noise_rms),
        onset_threshold_dbfs=_dbfs(detection.threshold_rms),
        layout=layout,
        onsets_seconds=tuple(onset / audio.sample_rate for onset in detection.onsets),
        keys=_normalize_metrics(raw),
    )


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


def _layout_dict(layout: Layout) -> dict[str, object]:
    return {
        "schema_version": 1,
        "name": layout.name,
        "capture_order": list(layout.capture_order),
        "keys": [
            {
                "id": key.key_id,
                "label": key.label,
                "x": _round(key.x),
                "y": _round(key.y),
                "w": _round(key.width),
                "h": _round(key.height),
                "group": key.group,
            }
            for key in layout.keys
        ],
    }


def _analysis_dict(report: AnalysisReport) -> dict[str, object]:
    return {
        "schema_version": 1,
        "tool_version": __version__,
        "recording": {
            "name": report.recording_name,
            "sample_rate": report.sample_rate,
            "channels": report.channels,
            "duration_seconds": _round(report.duration_seconds),
        },
        "detection": {
            "noise_floor_dbfs": _round(report.noise_floor_dbfs),
            "onset_threshold_dbfs": _round(report.onset_threshold_dbfs),
            "onsets_seconds": [_round(value) for value in report.onsets_seconds],
            "minimum_gap_ms": 180,
            "analysis_window_ms": 320,
        },
        "layout": _layout_dict(report.layout),
        "keys": [
            {
                "key_id": key.key_id,
                "label": key.label,
                "group": key.group,
                "onset_seconds": _round(key.onset_seconds),
                "peak_dbfs": _round(key.peak_dbfs),
                "rms_dbfs": _round(key.rms_dbfs),
                "spectral_centroid_hz": _round(key.spectral_centroid_hz),
                "dominant_frequency_hz": _round(key.dominant_frequency_hz),
                "decay_ms": _round(key.decay_ms),
                "loudness_delta_db": _round(key.loudness_delta_db),
                "centroid_delta_percent": _round(key.centroid_delta_percent),
                "decay_delta_percent": _round(key.decay_delta_percent),
                "deviation_score": _round(key.deviation_score),
                "flags": list(key.flags),
            }
            for key in report.keys
        ],
    }


def _heat_color(score: float) -> str:
    amount = min(1.0, max(0.0, score / 100.0))
    red = round(39 + 216 * amount)
    green = round(118 - 51 * amount)
    blue = round(196 - 104 * amount)
    return f"#{red:02x}{green:02x}{blue:02x}"


def _spreadsheet_safe(value: str) -> str:
    return f"'{value}" if value.lstrip().startswith(("=", "+", "-", "@")) else value


def _svg(layout: Layout, scores: dict[str, float], title: str) -> str:
    scale = 74.0
    padding = 18.0
    gap = 5.0
    max_x = max(key.x + key.width for key in layout.keys)
    max_y = max(key.y + key.height for key in layout.keys)
    width = padding * 2 + max_x * scale
    height = padding * 2 + max_y * scale
    key_elements: list[str] = []
    for key in layout.keys:
        x = padding + key.x * scale
        y = padding + key.y * scale
        key_width = key.width * scale - gap
        key_height = key.height * scale - gap
        score = scores[key.key_id]
        label = html.escape(key.label)
        key_elements.append(
            f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{key_width:.1f}" '
            f'height="{key_height:.1f}" rx="8" fill="{_heat_color(score)}"/>'
            f'<text x="{x + key_width / 2:.1f}" y="{y + key_height / 2 - 3:.1f}" '
            f'text-anchor="middle" fill="#fff" font-size="13">{label}</text>'
            f'<text x="{x + key_width / 2:.1f}" y="{y + key_height / 2 + 14:.1f}" '
            f'text-anchor="middle" fill="#fff" font-size="10">{score:.0f}</text></g>'
        )
    safe_title = html.escape(title)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="title" '
        f'viewBox="0 0 {width:.1f} {height:.1f}">'
        f'<title id="title">{safe_title}</title><rect width="100%" height="100%" fill="#0b1220"/>'
        + "".join(key_elements)
        + "</svg>\n"
    )


def _analysis_csv(report: AnalysisReport) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "key_id",
            "label",
            "group",
            "onset_seconds",
            "peak_dbfs",
            "rms_dbfs",
            "spectral_centroid_hz",
            "dominant_frequency_hz",
            "decay_ms",
            "loudness_delta_db",
            "centroid_delta_percent",
            "decay_delta_percent",
            "deviation_score",
            "flags",
        ]
    )
    for key in report.keys:
        writer.writerow(
            [
                _spreadsheet_safe(key.key_id),
                _spreadsheet_safe(key.label),
                _spreadsheet_safe(key.group),
                _round(key.onset_seconds),
                _round(key.peak_dbfs),
                _round(key.rms_dbfs),
                _round(key.spectral_centroid_hz),
                _round(key.dominant_frequency_hz),
                _round(key.decay_ms),
                _round(key.loudness_delta_db),
                _round(key.centroid_delta_percent),
                _round(key.decay_delta_percent),
                _round(key.deviation_score),
                ";".join(key.flags),
            ]
        )
    return output.getvalue()


def _html_page(title: str, svg: str, rows: str, note: str) -> str:
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{html.escape(title)}</title>
<style>
body{{font:15px system-ui,sans-serif;max-width:1100px;margin:40px auto;
padding:0 20px;color:#172033}}
h1{{margin-bottom:4px}} .note{{color:#526075;max-width:80ch}}
svg{{width:100%;height:auto;border-radius:12px}}
table{{border-collapse:collapse;width:100%;margin-top:24px}}
th,td{{padding:8px;border-bottom:1px solid #d9e0ea;text-align:right}}
th:first-child,td:first-child{{text-align:left}}
</style><main><h1>{html.escape(title)}</h1><p class="note">{html.escape(note)}</p>{svg}
<table><thead><tr><th>Key</th><th>Loudness Δ dB</th><th>Centroid Δ %</th>
<th>Decay Δ %</th><th>Score</th></tr></thead>
<tbody>{rows}</tbody></table></main></html>
"""


def _analysis_html(report: AnalysisReport, svg: str) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(key.label)} ({html.escape(key.key_id)})</td>"
        f"<td>{key.loudness_delta_db:.2f}</td><td>{key.centroid_delta_percent:.2f}</td>"
        f"<td>{'n/a' if key.decay_delta_percent is None else f'{key.decay_delta_percent:.2f}'}</td>"
        f"<td>{key.deviation_score:.1f}</td></tr>"
        for key in report.keys
    )
    note = (
        "Deviation is relative to the median of each declared key group. It is not a sound-quality "
        "score or hardware diagnosis. Compare only controlled captures made in the same setup."
    )
    return _html_page(f"ThockMap — {report.layout.name}", svg, rows, note)


def _require_new_output(path: Path) -> None:
    if path.exists():
        raise ThockMapError(f"output path already exists: '{path}'")


def _write_files(path: Path, contents: dict[str, str]) -> None:
    try:
        path.mkdir(parents=True, exist_ok=False)
        for name, content in contents.items():
            (path / name).write_text(content, encoding="utf-8", newline="\n")
    except OSError as exc:
        raise ThockMapError(f"cannot write output directory '{path}': {exc}") from exc


def write_analysis(report: AnalysisReport, output: Path | str) -> None:
    """Write all deterministic analysis artifacts to a new directory."""

    output_path = Path(output)
    _require_new_output(output_path)
    svg = _svg(
        report.layout,
        {key.key_id: key.deviation_score for key in report.keys},
        f"ThockMap deviation heatmap for {report.layout.name}",
    )
    contents = {
        "report.json": json.dumps(
            _analysis_dict(report), ensure_ascii=False, indent=2, sort_keys=True
        )
        + "\n",
        "metrics.csv": _analysis_csv(report),
        "heatmap.svg": svg,
        "report.html": _analysis_html(report, svg),
    }
    _write_files(output_path, contents)


def _report_rows(payload: dict[str, object], context: str) -> dict[str, dict[str, object]]:
    raw_rows = _as_list(payload.get("keys"), f"{context}.keys")
    rows: dict[str, dict[str, object]] = {}
    for index, raw_row in enumerate(raw_rows):
        row = _as_object(raw_row, f"{context}.keys[{index}]")
        key_id = _required_string(row, "key_id", f"{context}.keys[{index}]")
        if key_id in rows:
            raise ThockMapError(f"{context}.keys contains duplicate key id '{key_id}'")
        rows[key_id] = row
    return rows


def _optional_number(payload: dict[str, object], field: str, context: str) -> float | None:
    if payload.get(field) is None:
        return None
    return _required_number(payload, field, context)


def compare_report_files(baseline_path: Path | str, candidate_path: Path | str) -> ComparisonReport:
    """Compare two serialized analysis reports after validating their layouts."""

    baseline_file = Path(baseline_path)
    candidate_file = Path(candidate_path)
    baseline = _read_json_object(baseline_file, "baseline report")
    candidate = _read_json_object(candidate_file, "candidate report")
    if baseline.get("schema_version") != 1 or candidate.get("schema_version") != 1:
        raise ThockMapError("reports must use schema_version 1")
    baseline_layout = _parse_layout(
        _as_object(baseline.get("layout"), "baseline report.layout"), "baseline report.layout"
    )
    candidate_layout = _parse_layout(
        _as_object(candidate.get("layout"), "candidate report.layout"), "candidate report.layout"
    )
    if baseline_layout != candidate_layout:
        raise ThockMapError("reports use different layouts")

    baseline_rows = _report_rows(baseline, "baseline report")
    candidate_rows = _report_rows(candidate, "candidate report")
    expected_ids = set(baseline_layout.capture_order)
    if set(baseline_rows) != expected_ids or set(candidate_rows) != expected_ids:
        raise ThockMapError("report keys do not match the declared layout")

    keys_by_id = {key.key_id: key for key in baseline_layout.keys}
    compared: list[ComparisonKey] = []
    for key_id in baseline_layout.capture_order:
        before = baseline_rows[key_id]
        after = candidate_rows[key_id]
        loudness = _required_number(after, "loudness_delta_db", "candidate key") - _required_number(
            before, "loudness_delta_db", "baseline key"
        )
        centroid = _required_number(
            after, "centroid_delta_percent", "candidate key"
        ) - _required_number(before, "centroid_delta_percent", "baseline key")
        before_decay = _optional_number(before, "decay_delta_percent", "baseline key")
        after_decay = _optional_number(after, "decay_delta_percent", "candidate key")
        decay = None if before_decay is None or after_decay is None else after_decay - before_decay
        components = [abs(loudness) / 6.0, abs(centroid) / 50.0]
        if decay is not None:
            components.append(abs(decay) / 80.0)
        key = keys_by_id[key_id]
        compared.append(
            ComparisonKey(
                key_id=key_id,
                label=key.label,
                group=key.group,
                x=key.x,
                y=key.y,
                width=key.width,
                height=key.height,
                loudness_delta_change_db=loudness,
                centroid_delta_change_percent=centroid,
                decay_delta_change_percent=decay,
                change_score=min(100.0, statistics.fmean(components) * 100.0),
            )
        )
    return ComparisonReport(
        baseline_name=baseline_file.parent.name or baseline_file.name,
        candidate_name=candidate_file.parent.name or candidate_file.name,
        layout=baseline_layout,
        keys=tuple(compared),
    )


def _comparison_dict(report: ComparisonReport) -> dict[str, object]:
    return {
        "schema_version": 1,
        "tool_version": __version__,
        "baseline": report.baseline_name,
        "candidate": report.candidate_name,
        "layout": _layout_dict(report.layout),
        "keys": [
            {
                "key_id": key.key_id,
                "label": key.label,
                "group": key.group,
                "loudness_delta_change_db": _round(key.loudness_delta_change_db),
                "centroid_delta_change_percent": _round(key.centroid_delta_change_percent),
                "decay_delta_change_percent": _round(key.decay_delta_change_percent),
                "change_score": _round(key.change_score),
            }
            for key in report.keys
        ],
    }


def _comparison_csv(report: ComparisonReport) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "key_id",
            "label",
            "group",
            "loudness_delta_change_db",
            "centroid_delta_change_percent",
            "decay_delta_change_percent",
            "change_score",
        ]
    )
    for key in report.keys:
        writer.writerow(
            [
                _spreadsheet_safe(key.key_id),
                _spreadsheet_safe(key.label),
                _spreadsheet_safe(key.group),
                _round(key.loudness_delta_change_db),
                _round(key.centroid_delta_change_percent),
                _round(key.decay_delta_change_percent),
                _round(key.change_score),
            ]
        )
    return output.getvalue()


def _comparison_html(report: ComparisonReport, svg: str) -> str:
    def display_decay(value: float | None) -> str:
        return "n/a" if value is None else f"{value:.2f}"

    rows = "".join(
        f"<tr><td>{html.escape(key.label)} ({html.escape(key.key_id)})</td>"
        f"<td>{key.loudness_delta_change_db:.2f}</td>"
        f"<td>{key.centroid_delta_change_percent:.2f}</td>"
        f"<td>{display_decay(key.decay_delta_change_percent)}</td>"
        f"<td>{key.change_score:.1f}</td></tr>"
        for key in report.keys
    )
    note = (
        "Values are candidate-minus-baseline changes in within-session group deviations. "
        "They reduce gain sensitivity but do not prove that a modification caused the change."
    )
    return _html_page(f"ThockMap comparison — {report.layout.name}", svg, rows, note)


def write_comparison(report: ComparisonReport, output: Path | str) -> None:
    """Write all deterministic comparison artifacts to a new directory."""

    output_path = Path(output)
    _require_new_output(output_path)
    svg = _svg(
        report.layout,
        {key.key_id: key.change_score for key in report.keys},
        f"ThockMap before/after change map for {report.layout.name}",
    )
    contents = {
        "comparison.json": json.dumps(
            _comparison_dict(report), ensure_ascii=False, indent=2, sort_keys=True
        )
        + "\n",
        "comparison.csv": _comparison_csv(report),
        "comparison.svg": svg,
        "comparison.html": _comparison_html(report, svg),
    }
    _write_files(output_path, contents)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="thockmap",
        description=(
            "Map controlled keyboard recordings into per-key acoustic consistency heatmaps."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    analyze_parser = commands.add_parser("analyze", help="analyze one controlled WAV recording")
    analyze_parser.add_argument("recording")
    analyze_parser.add_argument("--layout", required=True)
    analyze_parser.add_argument("--output", required=True)
    compare_parser = commands.add_parser("compare", help="compare two analysis reports")
    compare_parser.add_argument("baseline")
    compare_parser.add_argument("candidate")
    compare_parser.add_argument("--output", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. Expected boundary failures return one actionable error."""

    arguments = _build_parser().parse_args(None if argv is None else list(argv))
    command = cast(str, arguments.command)
    try:
        if command == "analyze":
            output = Path(cast(str, arguments.output))
            _require_new_output(output)
            report = analyze(
                Path(cast(str, arguments.recording)),
                load_layout(Path(cast(str, arguments.layout))),
            )
            write_analysis(report, output)
        else:
            output = Path(cast(str, arguments.output))
            _require_new_output(output)
            comparison = compare_report_files(
                Path(cast(str, arguments.baseline)), Path(cast(str, arguments.candidate))
            )
            write_comparison(comparison, output)
    except ThockMapError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
