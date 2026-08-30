# Implementation plan

## Slice 1 — Contracts and signal ingestion

Write failing tests for layout validation, PCM ingestion, onset count, silence, clipping, and excessive noise. Implement only enough layout/audio/detection code to pass them.

## Slice 2 — Measurements and reports

Write failing tests for frequency, loudness ordering, decay, group deviations, deterministic JSON/CSV, and SVG geometry. Implement the FFT/measurement pipeline and renderers.

## Slice 3 — Comparison and CLI

Write failing tests for normalized before/after changes, incompatible layouts, capture failure without partial output, artifacts, and exit codes. Implement commands and report schemas.

## Slice 4 — Reproducible demonstration

Generate two deterministic WAV sessions for a small physical layout, analyze both, compare them, and keep the generator plus layout in the repository.

## Slice 5 — Shipping surface

Add bilingual documentation, troubleshooting, policies, changelog, license, CI, release automation, and one local release gate.

## Slice 6 — Public verification

Commit exact project paths, create the public repository, push, wait for CI, tag v0.1.0, publish wheel/sdist/demo assets, install the downloaded wheel in a clean environment, verify contributors, then send Gmail.

