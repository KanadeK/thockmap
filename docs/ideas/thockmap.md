# ThockMap idea brief

## Problem and product

Mechanical-keyboard builders can hear that one key sounds different, but comparing an entire board by ear is slow and hard to repeat. Existing open-source projects found during discovery either play switch sounds, recognize keystrokes as an acoustic side channel, or summarize an entire recording. They do not map controlled, sequential recordings back onto physical key positions for board-level consistency work.

ThockMap is an offline CLI that turns a deliberate key-by-key WAV recording into per-key acoustic measurements, a physical-keyboard SVG/HTML deviation heatmap, JSON/CSV evidence, and a normalized before/after comparison. The shareable heatmap is the distribution hook; the measurements and reproducible capture protocol are the durable utility.

## Honest scope

ThockMap measures relative consistency inside a controlled recording. It does not assign a universal "thock score," identify switch brands, diagnose hardware faults, or compare recordings made with different microphones, rooms, placements, or gain settings.

Version 0.1 accepts 16-bit PCM mono/stereo WAV files containing one separated press per layout key, in declared capture order. It is not a live recorder or GUI.

## Novelty decision

The selected mechanism combines physical layout mapping, per-key acoustic measurements, group-relative deviations, explicit capture failures, and normalized before/after evidence. This is materially different from the local portfolio's config linters, Morse-timing analyzer, image-measurement tools, and report shells.

A GitHub discovery refresh on 2026-08-30 found adjacent projects, but no examined repository with this complete mechanism:

- [kbd-audio](https://github.com/ggerganov/kbd-audio) detects or identifies keystrokes for acoustic side-channel research;
- [MechSim](https://github.com/cjlangan/MechSim) and similar tools play mechanical-keyboard sounds rather than measure a real board;
- [SwitchesDB](https://github.com/heralden/switchesdb) compares force-distance datasets rather than per-key audio captures; and
- [keeb-doctor](https://github.com/nsa-brandon/keeb-doctor) analyzes digital chatter and dropped presses rather than acoustic consistency.

Repository search cannot prove that no similar project exists. The selection claim is narrower: across multiple acoustic-analysis, sound-simulator, keyboard-heatmap, and hardware-diagnostic queries, the representative results did not combine controlled sequential WAV capture, declared physical mapping, group-relative sound metrics, and normalized before/after reports. The attention hypothesis is likewise not a guarantee: a shareable keyboard heatmap, an immediate tuning use case, deterministic demo data, and zero-upload processing make the project easy to understand and try.

Rejected candidates:

- ExactBag overlaps local LootLint's without-replacement loot analysis.
- ClockFuse overlaps ExifTool and existing drift-aware synchronization tools.
- SensorProof is too close to the local image-measurement pattern and commercial dust-removal workflows.
- ByteBack faces mature ftfy/convmv/archive-tool competition and needs a much larger trust surface.
