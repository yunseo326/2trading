param(
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$PipelineIds
)

$ErrorActionPreference = 'Stop'
$researchPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
if (-not (Test-Path -LiteralPath $researchPython)) {
    $researchPython = (Get-Command python -ErrorAction Stop).Source
}

$researchOldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$PSScriptRoot/.runtime_pkgs;$PSScriptRoot;$researchOldPath"
    $arguments = @('-B', 'experiments/verify_pipeline_runs.py')
    if ($PipelineIds.Count -gt 0) {
        $arguments += $PipelineIds
    }
    & $researchPython @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Research verification failed (exit $LASTEXITCODE)"
    }
} finally {
    $env:PYTHONPATH = $researchOldPath
}
