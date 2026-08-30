from __future__ import annotations

import csv
import json
import math
import struct
import wave
from collections.abc import Sequence
from pathlib import Path

import pytest

from thockmap import ThockMapError, analyze, load_layout, main, read_wav


def write_layout(path: Path, *, name: str = "Test pad") -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "name": name,
                "capture_order": ["k1", "k2", "k3", "k4"],
                "keys": [
                    {"id": "k1", "label": "1", "x": 0, "y": 0, "w": 1, "h": 1, "group": "main"},
                    {"id": "k2", "label": "2", "x": 1, "y": 0, "w": 1, "h": 1, "group": "main"},
                    {"id": "k3", "label": "3", "x": 0, "y": 1, "w": 1, "h": 1, "group": "main"},
                    {"id": "k4", "label": "4", "x": 1, "y": 1, "w": 1, "h": 1, "group": "main"},
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def write_recording(
    path: Path,
    hits: Sequence[tuple[float, float, float]] = (
        (440.0, 0.45, 0.10),
        (500.0, 0.45, 0.10),
        (560.0, 0.45, 0.10),
        (620.0, 0.45, 0.10),
    ),
    *,
    sample_rate: int = 16_000,
    noise_amplitude: float = 0.0,
    clipped: bool = False,
) -> Path:
    lead_seconds = 0.6
    gap_seconds = 0.45
    total_seconds = lead_seconds + len(hits) * gap_seconds + 0.5
    samples: list[int] = []
    for index in range(round(total_seconds * sample_rate)):
        time = index / sample_rate
        value = noise_amplitude * math.sin(2 * math.pi * 137 * time)
        for hit_index, (frequency, amplitude, decay_seconds) in enumerate(hits):
            elapsed = time - (lead_seconds + hit_index * gap_seconds)
            if 0 <= elapsed < 0.32:
                value += (
                    amplitude
                    * math.sin(2 * math.pi * frequency * elapsed)
                    * math.exp(-elapsed / decay_seconds)
                )
        if clipped and lead_seconds <= time < lead_seconds + 0.08:
            value = 1.0
        value = max(-1.0, min(1.0, value))
        samples.append(round(value * 32767))

    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return path


def test_layout_and_wav_boundary(tmp_path: Path) -> None:
    layout_path = write_layout(tmp_path / "layout.json")
    layout = load_layout(layout_path)
    assert layout.capture_order == ("k1", "k2", "k3", "k4")
    assert layout.keys[1].x == 1

    audio = read_wav(write_recording(tmp_path / "capture.wav"))
    assert (audio.sample_rate, audio.channels) == (16_000, 1)
    assert -1.0 <= min(audio.samples) <= max(audio.samples) <= 1.0

    payload = json.loads(layout_path.read_text(encoding="utf-8"))
    payload["capture_order"] = ["k1", "k1", "k3", "missing"]
    layout_path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ThockMapError, match="capture_order must contain every key id exactly once"):
        load_layout(layout_path)

    bad_wav = tmp_path / "not.wav"
    bad_wav.write_bytes(b"not a wave file")
    with pytest.raises(ThockMapError, match="valid RIFF/WAVE"):
        read_wav(bad_wav)


def test_layout_rejects_invalid_schema_geometry_and_json(tmp_path: Path) -> None:
    path = write_layout(tmp_path / "layout.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 2
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ThockMapError, match="schema_version must be 1"):
        load_layout(path)

    payload["schema_version"] = 1
    payload["keys"][1]["id"] = "k1"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ThockMapError, match="ids must be unique"):
        load_layout(path)

    payload["keys"][1]["id"] = "k2"
    payload["keys"][1]["w"] = 0
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ThockMapError, match="must be positive"):
        load_layout(path)

    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ThockMapError, match="not valid JSON"):
        load_layout(path)


def test_wav_accepts_stereo_and_rejects_unsupported_boundaries(tmp_path: Path) -> None:
    mono = read_wav(write_recording(tmp_path / "mono.wav"))
    stereo_path = tmp_path / "stereo.wav"
    stereo_samples = [round(sample * 32767) for sample in mono.samples]
    interleaved = [sample for value in stereo_samples for sample in (value, value)]
    with wave.open(str(stereo_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(mono.sample_rate)
        output.writeframes(struct.pack(f"<{len(interleaved)}h", *interleaved))
    stereo = read_wav(stereo_path)
    assert stereo.channels == 2
    assert stereo.samples[1000] == pytest.approx(mono.samples[1000], abs=1e-4)

    eight_bit = tmp_path / "eight-bit.wav"
    with wave.open(str(eight_bit), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(1)
        output.setframerate(16_000)
        output.writeframes(bytes([128]) * 16_000)
    with pytest.raises(ThockMapError, match="16-bit PCM"):
        read_wav(eight_bit)

    low_rate = tmp_path / "low-rate.wav"
    with wave.open(str(low_rate), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(4_000)
        output.writeframes(struct.pack("<4000h", *([0] * 4000)))
    with pytest.raises(ThockMapError, match="at least 8000 Hz"):
        read_wav(low_rate)


def test_analysis_maps_hits_and_measures_frequency_and_decay(tmp_path: Path) -> None:
    layout = load_layout(write_layout(tmp_path / "layout.json"))
    report = analyze(write_recording(tmp_path / "four.wav"), layout)
    assert [key.key_id for key in report.keys] == ["k1", "k2", "k3", "k4"]
    assert len(report.onsets_seconds) == 4
    assert report.keys[0].dominant_frequency_hz == pytest.approx(440, abs=12)
    assert report.keys[3].dominant_frequency_hz == pytest.approx(620, abs=12)
    assert all(key.decay_ms is not None and key.decay_ms > 0 for key in report.keys)


def test_analysis_preserves_loudness_order_and_group_deviation(tmp_path: Path) -> None:
    layout = load_layout(write_layout(tmp_path / "layout.json"))
    recording = write_recording(
        tmp_path / "levels.wav",
        hits=((440, 0.15, 0.1), (440, 0.3, 0.1), (440, 0.45, 0.1), (440, 0.6, 0.1)),
    )
    report = analyze(recording, layout)
    peaks = [key.peak_dbfs for key in report.keys]
    assert peaks == sorted(peaks)
    assert report.keys[0].loudness_delta_db < 0
    assert report.keys[-1].loudness_delta_db > 0


@pytest.mark.parametrize(
    ("hits", "message"),
    [
        ((), "recording is silent"),
        (((440, 0.45, 0.1),) * 3, "detected 3 hits; layout requires 4"),
        (((440, 0.45, 0.1),) * 5, "detected 5 hits; layout requires 4"),
    ],
)
def test_analysis_rejects_silence_and_wrong_hit_count(
    tmp_path: Path, hits: Sequence[tuple[float, float, float]], message: str
) -> None:
    layout = load_layout(write_layout(tmp_path / "layout.json"))
    with pytest.raises(ThockMapError, match=message):
        analyze(write_recording(tmp_path / "bad.wav", hits=hits), layout)


def test_analysis_rejects_clipping_and_high_lead_in_noise(tmp_path: Path) -> None:
    layout = load_layout(write_layout(tmp_path / "layout.json"))
    with pytest.raises(ThockMapError, match="clipped"):
        analyze(write_recording(tmp_path / "clipped.wav", clipped=True), layout)
    with pytest.raises(ThockMapError, match="lead-in noise"):
        analyze(write_recording(tmp_path / "noisy.wav", noise_amplitude=0.08), layout)


def test_cli_writes_reports_and_capture_failure_is_atomic(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    layout = write_layout(tmp_path / "layout.json")
    recording = write_recording(tmp_path / "capture.wav")
    output = tmp_path / "analysis"
    assert main(["analyze", str(recording), "--layout", str(layout), "--output", str(output)]) == 0
    assert {path.name for path in output.iterdir()} == {
        "heatmap.svg",
        "metrics.csv",
        "report.html",
        "report.json",
    }
    payload = json.loads((output / "report.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert len(payload["keys"]) == 4
    assert "<svg" in (output / "heatmap.svg").read_text(encoding="utf-8")

    failed = tmp_path / "failed"
    missing = write_recording(tmp_path / "missing.wav", hits=((440, 0.4, 0.1),) * 3)
    assert main(["analyze", str(missing), "--layout", str(layout), "--output", str(failed)]) == 1
    assert not failed.exists()
    assert "error: detected 3 hits; layout requires 4" in capsys.readouterr().err

    existing = tmp_path / "existing"
    existing.mkdir()
    assert (
        main(["analyze", str(recording), "--layout", str(layout), "--output", str(existing)]) == 1
    )
    assert "output path already exists" in capsys.readouterr().err


def test_compare_reports_change_and_rejects_layout_mismatch(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    layout = write_layout(tmp_path / "layout.json")
    baseline_wav = write_recording(tmp_path / "baseline.wav")
    candidate_wav = write_recording(
        tmp_path / "candidate.wav",
        hits=((440, 0.45, 0.1), (500, 0.45, 0.1), (560, 0.18, 0.05), (620, 0.45, 0.1)),
    )
    baseline = tmp_path / "baseline"
    candidate = tmp_path / "candidate"
    for recording, output in ((baseline_wav, baseline), (candidate_wav, candidate)):
        assert (
            main(["analyze", str(recording), "--layout", str(layout), "--output", str(output)]) == 0
        )

    comparison = tmp_path / "comparison"
    assert (
        main(
            [
                "compare",
                str(baseline / "report.json"),
                str(candidate / "report.json"),
                "--output",
                str(comparison),
            ]
        )
        == 0
    )
    payload = json.loads((comparison / "comparison.json").read_text(encoding="utf-8"))
    changed = {key["key_id"]: key for key in payload["keys"]}
    assert changed["k3"]["loudness_delta_change_db"] < -5
    assert {path.name for path in comparison.iterdir()} == {
        "comparison.csv",
        "comparison.html",
        "comparison.json",
        "comparison.svg",
    }

    incompatible = json.loads((baseline / "report.json").read_text(encoding="utf-8"))
    incompatible["layout"]["name"] = "Different board"
    other = tmp_path / "other.json"
    other.write_text(json.dumps(incompatible), encoding="utf-8")
    failed = tmp_path / "failed-comparison"
    assert (
        main(["compare", str(baseline / "report.json"), str(other), "--output", str(failed)]) == 1
    )
    assert "reports use different layouts" in capsys.readouterr().err
    assert not failed.exists()

    incompatible["schema_version"] = 2
    other.write_text(json.dumps(incompatible), encoding="utf-8")
    assert (
        main(["compare", str(baseline / "report.json"), str(other), "--output", str(failed)]) == 1
    )
    assert "schema_version 1" in capsys.readouterr().err


def test_csv_outputs_neutralize_formula_like_layout_fields(tmp_path: Path) -> None:
    layout_path = write_layout(tmp_path / "layout.json")
    payload = json.loads(layout_path.read_text(encoding="utf-8"))
    dangerous = ["=1+1", "+2+2", "-3+3", "@SUM(A1:A2)"]
    payload["capture_order"] = dangerous
    for key, value in zip(payload["keys"], dangerous, strict=True):
        key["id"] = value
        key["label"] = value
        key["group"] = value
    layout_path.write_text(json.dumps(payload), encoding="utf-8")

    recording = write_recording(tmp_path / "capture.wav")
    baseline = tmp_path / "baseline"
    candidate = tmp_path / "candidate"
    for output in (baseline, candidate):
        assert (
            main(["analyze", str(recording), "--layout", str(layout_path), "--output", str(output)])
            == 0
        )

    with (baseline / "metrics.csv").open(encoding="utf-8", newline="") as source:
        analysis_rows = list(csv.reader(source))[1:]
    assert [row[:3] for row in analysis_rows] == [
        [f"'{value}", f"'{value}", f"'{value}"] for value in dangerous
    ]

    comparison = tmp_path / "comparison"
    assert (
        main(
            [
                "compare",
                str(baseline / "report.json"),
                str(candidate / "report.json"),
                "--output",
                str(comparison),
            ]
        )
        == 0
    )
    with (comparison / "comparison.csv").open(encoding="utf-8", newline="") as source:
        comparison_rows = list(csv.reader(source))[1:]
    assert [row[:3] for row in comparison_rows] == [
        [f"'{value}", f"'{value}", f"'{value}"] for value in dangerous
    ]
