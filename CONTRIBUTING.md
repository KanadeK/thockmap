# Contributing to ThockMap

ThockMap accepts focused fixes and measurement improvements that preserve its honest scope: controlled recordings, relative evidence, and no universal sound-quality verdict.

## Development setup

```powershell
uv sync --locked
powershell -ExecutionPolicy Bypass -File scripts/check.ps1
```

The release gate is the acceptance command. It formats nothing and fails at the first broken stage. On failure, read the named stage and retained `.check-output` artifacts, repair the cause, then rerun the same command.

## Change rules

- Write or update a failing test before changing behavior.
- Keep runtime dependencies at zero unless a concrete requirement cannot be met by the standard library and the maintenance tradeoff is documented.
- Validate WAV, JSON, report files, paths, and other external inputs. Do not add speculative checks inside trusted internal flows.
- Never catch broad exceptions or replace an invalid measurement with a silent default.
- Do not introduce an absolute “thock score,” switch diagnosis, natural-typing key identification, telemetry, or network upload under an unrelated change.
- Update `README.md` and `README.zh-CN.md` together when user-visible behavior changes.
- Keep pull requests single-purpose and include the exact acceptance command and result.

New signal-processing behavior should document the capture assumption, measurement definition, expected failure, and a deterministic synthetic fixture. Human listening can supplement automated evidence; it cannot replace it.

