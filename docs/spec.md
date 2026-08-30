# ThockMap v0.1 specification

Status: accepted for autonomous implementation on 2026-08-27.

## Goal

Given a controlled WAV recording and a physical-key layout, produce reproducible per-key acoustic measurements, a keyboard-shaped deviation heatmap, and an optional normalized comparison between two sessions.

The primary user is a keyboard builder who wants to locate inconsistent keys and preserve evidence from before/after tuning experiments without uploading recordings.

## Commands and artifacts

```text
thockmap analyze RECORDING.wav --layout LAYOUT.json --output DIRECTORY
thockmap compare BASELINE/report.json CANDIDATE/report.json --output DIRECTORY
```

Analysis creates a new directory containing `report.json`, `metrics.csv`, `heatmap.svg`, and `report.html`. Comparison creates `comparison.json`, `comparison.csv`, `comparison.svg`, and `comparison.html`. JSON is the versioned source of truth; HTML is script-free.

## WAV contract

- RIFF/WAVE, uncompressed 16-bit integer PCM;
- one or two channels, mixed to mono for analysis;
- sample rate at least 8 kHz;
- at least 500 ms of quiet lead-in;
- one deliberately separated key press per `capture_order` item;
- the same room, microphone position, device gain, and striking method for comparisons.

## Layout contract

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

Key ids are unique and `capture_order` contains every id exactly once. Coordinates and dimensions are finite numbers; widths and heights are positive. `group` defines which keys supply one another's median reference.

## Processing contract

1. Mix PCM samples to mono floats in `[-1, 1)`.
2. Measure lead-in noise and reject a floor too high for reliable onset detection.
3. Detect energy onsets using a fixed window, noise-relative threshold, hysteresis, and minimum inter-hit gap.
4. Reject silence, clipping, or a hit count different from the layout count. Capture failures create no output directory.
5. Map hits to `capture_order` and measure peak dBFS, early-window RMS dBFS, spectral centroid, dominant frequency, and observable 20 dB decay time.
6. Compare each metric with the median of the key's group. Report deviation, never taste or quality.

Reports record the tool version, audio facts, layout geometry, detection settings, onsets, raw metrics, normalized deviations, and explicit flags. Values are rounded only when serialized.

## Architecture

The version 0.1 runtime is one directional pipeline: CLI boundary → validated immutable layout/audio models → PCM decoding → onset detection → per-hit spectral/level/decay measurements → group normalization → deterministic serializers. JSON is the only report source of truth; CSV, SVG, and script-free HTML are projections of the same in-memory report. The package has no runtime dependencies, network adapter, database, background process, or alternate analysis path.

## Comparison contract

Reports are comparable only when layout name, ids, order, geometry, and groups match. Comparison uses within-session group deviations, reducing—but not eliminating—recording-gain differences. It reports candidate-minus-baseline changes and does not claim causality.

## Failure behavior

Expected boundary failures print one actionable `error:` message to stderr and return exit code 1. CLI syntax errors use argparse exit code 2. Unexpected programming errors are not swallowed.

Diagnosed failures are malformed or unsupported WAV, silence, excessive lead-in noise, clipping, missing/extra hits, invalid layout, incompatible reports, and an existing output path.

## Privacy and security

All processing is local. ThockMap performs no network calls, shell execution, dynamic code loading, or HTML scripting. User-provided paths, WAV, JSON, and report JSON are validated system boundaries.

## Non-goals

- live capture, GUI, browser app, or cloud account;
- natural-typing segmentation or automatic key identity;
- switch classification, fault diagnosis, or absolute sound-quality scoring;
- compressed audio, denoising, or audio editing;
- cross-room or cross-microphone ranking.

## Release success criteria

The release is complete only when deterministic tests cover promised behavior and failures; lint, format, strict types, coverage, build, and clean-wheel installation pass; generated WAV examples reproduce analysis and comparison; bilingual docs include capture and repair procedures; GitHub repository, CI, tag, Release, assets, contributors, and published installation are verified; and the owner receives Gmail evidence.
