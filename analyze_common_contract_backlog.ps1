param()

$ErrorActionPreference = 'Stop'
$analysisPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if (-not (Test-Path -LiteralPath $analysisPython)) {
    $analysisPython = (Get-Command python -ErrorAction Stop).Source
}

$analysisOldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$PSScriptRoot/.runtime_pkgs;$PSScriptRoot;$analysisOldPath"
    & $analysisPython -B experiments/analyze_common_contract_backlog.py
    if ($LASTEXITCODE -ne 0) {
        throw "Common-contract analysis failed (exit $LASTEXITCODE)"
    }
} finally {
    $env:PYTHONPATH = $analysisOldPath
}
