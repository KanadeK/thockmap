param(
    [string]$Python = "3.11"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$checkRoot = [System.IO.Path]::GetFullPath((Join-Path $repoRoot ".check-output"))
if ([System.IO.Path]::GetDirectoryName($checkRoot) -ne $repoRoot.TrimEnd("\", "/")) {
    throw "Refusing to use a check directory outside the repository."
}

$env:UV_CACHE_DIR = Join-Path $repoRoot ".uv-cache"
$demoInput = Join-Path $checkRoot "demo-input"
$baselineReport = Join-Path $checkRoot "baseline-report"
$candidateReport = Join-Path $checkRoot "candidate-report"
$comparisonReport = Join-Path $checkRoot "comparison-report"
$wheelReport = Join-Path $checkRoot "wheel-report"
$verifyVenv = Join-Path $checkRoot "verify-venv"
$pytestTemp = Join-Path $checkRoot "pytest"
$succeeded = $false

function Invoke-Checked {
    param(
        [string]$Name,
        [scriptblock]$Action
    )
    Write-Host "==> $Name"
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
}

Push-Location $repoRoot
try {
    if (Test-Path -LiteralPath $checkRoot) {
        Remove-Item -LiteralPath $checkRoot -Recurse -Force
    }
    New-Item -ItemType Directory -Path $checkRoot | Out-Null

    Invoke-Checked "locked environment" { uv lock --check }
    Invoke-Checked "dependency sync" { uv sync --locked --python $Python }
    Invoke-Checked "format check" { uv run --python $Python ruff format --check src tests examples }
    Invoke-Checked "lint" { uv run --python $Python ruff check src tests examples }
    Invoke-Checked "strict types" { uv run --python $Python mypy }
    Invoke-Checked "tests and branch coverage" {
        uv run --python $Python pytest -q --basetemp=$pytestTemp --cov=thockmap --cov-branch --cov-report=term-missing --cov-fail-under=90
    }
    Invoke-Checked "package build" { uv build --out-dir dist }
    Invoke-Checked "demo generation" {
        uv run --python $Python python examples/generate_demo.py --output $demoInput
    }
    Invoke-Checked "baseline analysis" {
        uv run --python $Python thockmap analyze (Join-Path $demoInput "baseline.wav") --layout (Join-Path $demoInput "layout.json") --output $baselineReport
    }
    Invoke-Checked "candidate analysis" {
        uv run --python $Python thockmap analyze (Join-Path $demoInput "candidate.wav") --layout (Join-Path $demoInput "layout.json") --output $candidateReport
    }
    Invoke-Checked "before/after comparison" {
        uv run --python $Python thockmap compare (Join-Path $baselineReport "report.json") (Join-Path $candidateReport "report.json") --output $comparisonReport
    }

    $wheel = Get-ChildItem -LiteralPath (Join-Path $repoRoot "dist") -Filter "thockmap-*.whl" |
        Sort-Object LastWriteTime |
        Select-Object -Last 1
    if ($null -eq $wheel) {
        throw "Package build did not produce a wheel."
    }
    Invoke-Checked "clean verification environment" { uv venv $verifyVenv --python $Python }
    $platform = [System.Environment]::OSVersion.Platform
    if ($platform -eq [System.PlatformID]::Win32NT) {
        $verifyPython = Join-Path $verifyVenv "Scripts\python.exe"
        $verifyCli = Join-Path $verifyVenv "Scripts\thockmap.exe"
    } else {
        $verifyPython = Join-Path $verifyVenv "bin/python"
        $verifyCli = Join-Path $verifyVenv "bin/thockmap"
    }
    Invoke-Checked "clean wheel install" { uv pip install --python $verifyPython $wheel.FullName }
    Invoke-Checked "installed CLI version" { & $verifyCli --version }
    Invoke-Checked "installed-wheel analysis" {
        & $verifyCli analyze (Join-Path $demoInput "baseline.wav") --layout (Join-Path $demoInput "layout.json") --output $wheelReport
    }
    $succeeded = $true
    Write-Host "THOCKMAP_RELEASE_GATE=PASS"
} finally {
    Pop-Location
    if ($succeeded -and (Test-Path -LiteralPath $checkRoot)) {
        Remove-Item -LiteralPath $checkRoot -Recurse -Force
    } elseif (Test-Path -LiteralPath $checkRoot) {
        Write-Host "Failure artifacts retained at $checkRoot"
    }
}
