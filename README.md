# ThockMap

[简体中文](README.zh-CN.md)

**Map a controlled key-by-key recording back onto a physical keyboard and find relative acoustic outliers—entirely offline.**

ThockMap is a command-line tool for keyboard builders who want reproducible evidence from a tuning session. It reads an uncompressed 16-bit PCM WAV recorded in a declared key order, measures each separated press, and writes a keyboard-shaped heatmap plus JSON, CSV, and script-free HTML reports. A second command compares two compatible sessions after normalizing each key against the median of its layout group.

ThockMap does **not** calculate an absolute “thock score,” identify switches, diagnose faults, or make recordings from different rooms, microphones, placements, gains, or striking methods comparable. It reports measurements and relative deviations; interpretation remains with the user.

## Quick start

From a source checkout:

```console
uv sync --locked
uv run thockmap analyze path/to/recording.wav --layout path/to/layout.json --output thockmap-report
```

Or reproduce a complete 12-key baseline/candidate comparison without supplying audio:

```console
uv run python examples/generate_demo.py --output demo-data
uv run thockmap analyze demo-data/baseline.wav --layout demo-data/layout.json --output demo-baseline
uv run thockmap analyze demo-data/candidate.wav --layout demo-data/layout.json --output demo-candidate
uv run thockmap compare demo-baseline/report.json demo-candidate/report.json --output demo-comparison
```

Open `demo-comparison/comparison.html` locally to inspect the deliberately weakened `R` key. The generator is deterministic, so this flow is also a compact acceptance and integration example.

Analyze a second recording into a different, new directory, then compare the two reports:

```console
uv run thockmap analyze path/to/candidate.wav --layout path/to/layout.json --output candidate-report
uv run thockmap compare thockmap-report/report.json candidate-report/report.json --output comparison-report
```

To smoke-test or run a wheel that you built or downloaded separately:

```console
uvx --from ./dist/thockmap-0.1.0-py3-none-any.whl thockmap --help
uvx --from ./dist/thockmap-0.1.0-py3-none-any.whl thockmap analyze path/to/recording.wav --layout path/to/layout.json --output wheel-report
```

The local wheel path is intentional; these commands do not claim that a particular GitHub Release or published asset has already been verified.

## Commands

```text
thockmap analyze RECORDING.wav --layout LAYOUT.json --output DIRECTORY
thockmap compare BASELINE/report.json CANDIDATE/report.json --output DIRECTORY
```

`DIRECTORY` must not already exist. ThockMap does not merge with or overwrite an earlier report.

### Analysis output

| File | Purpose |
| --- | --- |
| `report.json` | Versioned source of truth: audio facts, layout, detection settings, onsets, measurements, deviations, and flags |
| `metrics.csv` | Spreadsheet-ready per-key measurements and group-relative deviations |
| `heatmap.svg` | Standalone keyboard-shaped deviation heatmap |
| `report.html` | Script-free local report that explains and presents the same result |

### Comparison output

| File | Purpose |
| --- | --- |
| `comparison.json` | Versioned source of truth for candidate-minus-baseline changes |
| `comparison.csv` | Spreadsheet-ready per-key changes |
| `comparison.svg` | Standalone keyboard-shaped comparison map |
| `comparison.html` | Script-free local comparison report |

A failed capture or invalid input creates no output directory.

## Capture protocol

The protocol matters more than the microphone brand. For an analysis:

1. Fix the keyboard and microphone in place. Record the room, device, gain, distance, and striking method in your own session notes.
2. Record RIFF/WAVE, uncompressed 16-bit integer PCM, mono or stereo, at 8 kHz or higher. Stereo is mixed to mono for analysis.
3. Leave at least 500 ms of genuine room quiet at the beginning. ThockMap uses this lead-in to measure the noise floor.
4. Press each key exactly once in `capture_order`. Use deliberate, separated presses; do not type naturally.
5. Leave a clear quiet gap between presses. Do not trim away the lead-in, denoise the file, normalize clipped peaks, or splice missing presses into place.
6. For a comparison, keep the room, microphone, placement, device gain, keyboard position, and striking method unchanged. Use the same layout file.

The tool can reject a poor capture; it cannot reconstruct evidence that the recording did not preserve.

## Layout schema

Layouts are UTF-8 JSON. Version 1 has this shape:

```json
{
  "schema_version": 1,
  "name": "Demo pad",
  "capture_order": ["k1", "k2"],
  "keys": [
    {"id": "k1", "label": "1", "x": 0, "y": 0, "w": 1, "h": 1, "group": "standard"},
    {"id": "k2", "label": "2", "x": 1, "y": 0, "w": 1, "h": 1, "group": "standard"}
  ]
}
```

- Every key `id` must be unique.
- `capture_order` must contain every key id exactly once and defines the required recording order.
- `x`, `y`, `w`, and `h` must be finite numbers; `w` and `h` must be positive.
- `group` selects the peer keys whose median is the reference for that key. Use meaningful physical groups such as `standard`, `stabilized`, or `numpad`; a group with unlike keys produces an unlike reference.
- Geometry controls the SVG/HTML shape. It does not change onset detection.

## Method

For `analyze`, ThockMap:

1. decodes PCM samples and mixes channels to mono floats in `[-1, 1)`;
2. measures the quiet lead-in and rejects a noise floor that cannot support reliable onset detection;
3. finds energy onsets with fixed windows, a noise-relative threshold, hysteresis, and a minimum inter-hit gap;
4. rejects silence, clipping, or a detected hit count that differs from the layout;
5. maps hits to `capture_order` and measures peak dBFS, early-window RMS dBFS, spectral centroid, dominant frequency, and observable 20 dB decay time; and
6. compares each metric with the median of the key's `group`, recording raw values, deviations, and explicit flags.

For `compare`, both reports must have the same layout name, ids, capture order, geometry, and groups. The comparison subtracts the baseline group-relative deviation from the candidate group-relative deviation. This reduces recording-gain differences; it does not eliminate environmental variation or prove that a particular modification caused the change.

Values are rounded only when serialized. JSON is authoritative when presentation files and machine-readable data are being compared.

## Failure repair

Expected boundary failures print one actionable `error:` message to stderr and return exit code `1`. CLI syntax errors use exit code `2`. Unexpected programming errors are allowed to fail visibly.

| Failure | What it means | Repair |
| --- | --- | --- |
| Silence | No reliable separated presses were found | Confirm the recorder captured the keyboard, retain at least 500 ms of quiet lead-in, and record again at a usable level |
| Excessive lead-in noise | The measured floor is too high for reliable relative onset detection | Reduce room noise, move the microphone closer or set a more suitable gain, then recapture; do not denoise the old file |
| Clipping | One or more peaks reached the PCM limit, so their shape and level were lost | Reduce input gain or increase microphone distance and recapture; normalization cannot restore clipped samples |
| Missing or extra hit count | Detected onsets do not equal the number of `capture_order` items | Press each declared key exactly once, more slowly, with a clearer quiet gap; check that bumps and desk taps were not recorded |
| Invalid layout | The JSON, ids, order, geometry, dimensions, or groups violate the schema | Validate JSON syntax, make ids unique, list every id exactly once, and use finite coordinates with positive sizes |
| Incompatible reports | The two report layouts are not identical in the fields required for comparison | Re-analyze both recordings with the exact same layout file; do not hand-edit report JSON to force compatibility |
| Output path exists | ThockMap will not overwrite or merge output | Choose a new directory or archive the existing report before retrying |
| Unsupported WAV | The file is not the required RIFF/WAVE 16-bit integer PCM contract | Export an uncompressed 16-bit PCM mono/stereo WAV at 8 kHz or higher and retry |

## Limits

- Results are relative consistency evidence, not taste, quality, safety, or hardware-health verdicts.
- Natural typing, live capture, automatic key identity, switch classification, compressed audio, denoising, and audio editing are outside version 0.1.
- A 20 dB decay measurement is only meaningful when that decay is observable above the recording floor; flags must be read with the metric.
- Group medians depend on the groups you define. A stabilized spacebar should not silently become the reference for an ordinary letter key.
- Comparisons are intended for controlled before/after sessions, not rankings across users, rooms, microphones, or gain settings.

## Local acceptance

Run the repository's single acceptance entry point from PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

Treat the command's current exit status and output as evidence for the checkout you ran. This README does not claim that an unrun local gate, CI workflow, tag, Release, or release asset has passed.

## Privacy and security

Processing is local. ThockMap performs no network calls, shell execution, dynamic code loading, or HTML scripting. The documented artifact set does not copy the source WAV. Reports do contain your layout labels and derived measurements, so inspect them before sharing.

WAV, layout JSON, report JSON, and filesystem paths are untrusted system-boundary inputs and are validated before use. See [SECURITY.md](SECURITY.md) for vulnerability reporting.
Formula-like layout fields are prefixed with an apostrophe only in CSV exports so spreadsheet software treats them as text; JSON remains the authoritative unchanged value.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Behavioral changes must preserve the honest measurement boundary and update the English and Chinese documentation together.

## License

MIT. See [LICENSE](LICENSE).
