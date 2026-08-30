"""Generate deterministic baseline/candidate WAV captures for the demo layout."""

from __future__ import annotations

import argparse
import json
import math
import shutil
import struct
import wave
from collections.abc import Sequence
from pathlib import Path

SAMPLE_RATE = 16_000
LEAD_SECONDS = 0.6
GAP_SECONDS = 0.45
HIT_SECONDS = 0.32


def write_recording(path: Path, hits: Sequence[tuple[float, float, float]]) -> None:
    total_seconds = LEAD_SECONDS + len(hits) * GAP_SECONDS + 0.5
    samples: list[int] = []
    for index in range(round(total_seconds * SAMPLE_RATE)):
        time = index / SAMPLE_RATE
        value = 0.001 * math.sin(2 * math.pi * 127 * time)
        for hit_index, (frequency, amplitude, decay_seconds) in enumerate(hits):
            elapsed = time - (LEAD_SECONDS + hit_index * GAP_SECONDS)
            if 0 <= elapsed < HIT_SECONDS:
                value += (
                    amplitude
                    * math.sin(2 * math.pi * frequency * elapsed)
                    * math.exp(-elapsed / decay_seconds)
                )
        samples.append(round(max(-1.0, min(1.0, value)) * 32767))

    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("demo-data"))
    arguments = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    layout_path = root / "layouts" / "demo-pad.json"
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    hit_count = len(layout["capture_order"])
    baseline = [(340.0 + index * 35.0, 0.44, 0.085) for index in range(hit_count)]
    candidate = list(baseline)
    candidate[7] = (baseline[7][0], 0.18, 0.04)

    arguments.output.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(layout_path, arguments.output / "layout.json")
    write_recording(arguments.output / "baseline.wav", baseline)
    write_recording(arguments.output / "candidate.wav", candidate)
    print(f"Generated {hit_count}-key demo in {arguments.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
