param(
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$PosthocArgs
)
$ErrorActionPreference = 'Stop'
$posthocPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if (-not (Test-Path -LiteralPath $posthocPython)) { $posthocPython = (Get-Command python -ErrorAction Stop).Source }
$posthocOldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$PSScriptRoot/.runtime_pkgs;$PSScriptRoot;$posthocOldPath"
    & $posthocPython -B -m strategy_evaluation.atom_exit_posthoc @PosthocArgs
    if ($LASTEXITCODE -ne 0) { throw "ATOM_EXIT_POSTHOC command failed (exit $LASTEXITCODE)" }
} finally { $env:PYTHONPATH = $posthocOldPath }
