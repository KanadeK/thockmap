# Changelog

All notable changes are documented here. The project follows semantic versioning.

## [0.1.0] - 2026-08-30

### Added

- offline analysis of controlled mono/stereo 16-bit PCM WAV recordings;
- physical-layout mapping with declared capture order and peer groups;
- per-key peak/RMS loudness, spectral centroid, dominant frequency, and observable 20 dB decay measurements;
- group-relative deviation flags and standalone JSON, CSV, SVG, and script-free HTML reports;
- normalized before/after report comparison;
- explicit failures for silence, excessive lead-in noise, clipping, wrong hit counts, invalid layouts, incompatible reports, and existing output paths;
- deterministic 12-key baseline/candidate WAV generator;
- CSV formula neutralization for user-controlled layout fields while preserving exact JSON values;
- zero runtime dependencies, full local release gate, cross-platform CI, and tag-driven GitHub Release packaging.
