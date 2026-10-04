param(
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$ResearchArgs
)
$ErrorActionPreference = 'Stop'
$researchPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if (-not (Test-Path -LiteralPath $researchPython)) {
    $researchPython = (Get-Command python -ErrorAction Stop).Source
}
$researchOldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$PSScriptRoot/.runtime_pkgs;$PSScriptRoot;$researchOldPath"
    & $researchPython -B -m strategy_evaluation @ResearchArgs
    if ($LASTEXITCODE -ne 0) { throw "Research command failed (exit $LASTEXITCODE)" }
} finally {
    $env:PYTHONPATH = $researchOldPath
}
