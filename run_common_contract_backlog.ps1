param()

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$registryPath = Join-Path $projectRoot 'experiments/pipeline_registry.csv'
$backlogPath = Join-Path $projectRoot 'experiments/pipelines/common_contract_backlog.txt'
$researchRunner = Join-Path $projectRoot 'run_research.ps1'

if (-not (Test-Path -LiteralPath $backlogPath)) {
    throw "Backlog list not found: $backlogPath"
}
if (-not (Test-Path -LiteralPath $researchRunner)) {
    throw "Research runner not found: $researchRunner"
}

$completed = @{}
if (Test-Path -LiteralPath $registryPath) {
    Import-Csv $registryPath |
        Where-Object { $_.final_status -eq 'COMPLETED' } |
        ForEach-Object { $completed[$_.pipeline_id] = $true }
}

$definitions = @(
    Get-Content -LiteralPath $backlogPath |
        Where-Object { -not [string]::IsNullOrWhiteSpace($_) }
)

$executed = 0
$skipped = 0
foreach ($relativeDefinition in $definitions) {
    $definitionPath = Join-Path $projectRoot $relativeDefinition
    if (-not (Test-Path -LiteralPath $definitionPath)) {
        throw "Pipeline definition not found: $definitionPath"
    }

    $definition = Get-Content -Raw -LiteralPath $definitionPath | ConvertFrom-Json
    $pipelineId = [string]$definition.pipeline_id
    if ([string]::IsNullOrWhiteSpace($pipelineId)) {
        throw "pipeline_id is missing: $definitionPath"
    }

    if ($completed.ContainsKey($pipelineId)) {
        Write-Host "SKIP completed: $pipelineId"
        $skipped += 1
        continue
    }

    Write-Host "RUN: $pipelineId"
    & $researchRunner pipeline --definition $relativeDefinition
    if ($LASTEXITCODE -ne 0) {
        throw "Pipeline failed: $pipelineId (exit $LASTEXITCODE)"
    }
    $completed[$pipelineId] = $true
    $executed += 1
}

Write-Host "Backlog finished. executed=$executed skipped=$skipped total=$($definitions.Count)"
