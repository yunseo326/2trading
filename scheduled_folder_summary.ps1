$ErrorActionPreference = 'Stop'

$projectRoot = 'C:\Users\SAMSUNG\2trading'
$resultsDir = Join-Path $projectRoot 'results'
$logsDir = Join-Path $projectRoot 'logs\folder_summary'
$outputFile = Join-Path $resultsDir 'folder_summary_2026-09-12_1615.md'
$logFile = Join-Path $logsDir 'folder_summary_2026-09-12_1615.log'
$codexCmd = 'C:\Users\SAMSUNG\AppData\Roaming\npm\codex.cmd'

New-Item -ItemType Directory -Force -Path $resultsDir, $logsDir | Out-Null

$prompt = @'
현재 작업 폴더 C:\Users\SAMSUNG\2trading 전체를 읽기 전용으로 조사해 한국어 Markdown 요약을 작성해 주세요.

포함할 내용:
1. 이 프로젝트의 목적과 현재 구현 상태
2. 주요 폴더와 핵심 파일의 역할
3. 최근 작업 내용(progress.md와 git 상태/이력 참고)
4. 테스트 및 생성된 결과물 현황
5. 남아 있는 질문(question.md 참고), 위험 요소, 권장 다음 단계

규칙:
- 파일을 수정하거나 삭제하지 마세요.
- .git, cache, 대용량 생성 결과의 본문은 불필요하게 전부 읽지 마세요.
- 근거가 되는 파일 경로를 명시하세요.
- 확인하지 못한 내용은 추정이라고 표시하세요.
- 결과는 그 자체로 완결된 폴더 요약이어야 합니다.
'@

& $codexCmd exec --skip-git-repo-check --ephemeral -s read-only -a never -C $projectRoot -o $outputFile $prompt *> $logFile
$exitCode = $LASTEXITCODE
$finishedAt = Get-Date -Format 'yyyy-MM-dd HH:mm:ss zzz'

Add-Content -LiteralPath (Join-Path $projectRoot 'progress.md') -Encoding utf8 -Value "`n## $finishedAt - 예약 폴더 요약`n- [scheduler] 2026-09-12 16:15 KST 일회성 폴더 요약 작업 실행.`n- [artifact] ``results/folder_summary_2026-09-12_1615.md`` (Codex 종료 코드: $exitCode)`n- [log] ``logs/folder_summary/folder_summary_2026-09-12_1615.log```n"

exit $exitCode
