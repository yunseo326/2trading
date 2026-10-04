param(
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$PosthocArgs
)
$ErrorActionPreference = 'Stop'
$posthocPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if (-not (Test-Path -LiteralPath $posthocPython)) {
    $posthocPython = (Get-Command python -ErrorAction Stop).Source
}
$posthocOldPath = $env:PYTHONPATH
$posthocOldLoky = $env:LOKY_MAX_CPU_COUNT
try {
    $env:PYTHONPATH = "$PSScriptRoot/.runtime_pkgs;$PSScriptRoot;$posthocOldPath"
    $env:LOKY_MAX_CPU_COUNT = [Environment]::ProcessorCount.ToString()
    & $posthocPython -B -m strategy_evaluation.atom_posthoc_v2 @PosthocArgs
    if ($LASTEXITCODE -ne 0) { throw "ATOM_POSTHOC_V2 command failed (exit $LASTEXITCODE)" }
} finally {
    $env:PYTHONPATH = $posthocOldPath
    $env:LOKY_MAX_CPU_COUNT = $posthocOldLoky
}
