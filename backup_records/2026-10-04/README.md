# Backup and recovery record — 2026-10-04

Repository: yunseo326/2trading

Branch: `backup/2026-10-04`

Selected source files: 1929

## Restore

Read README.md, CURRENT_STATE.md and docs/strategy_evaluation/SYSTEM_GUIDE.md. Official entry: ./run_research.ps1 pipeline --definition experiments/pipelines/a1_donchian20_baseline.json. Code, tests, profiles, strategies, pipeline definitions, registries, manifests and summaries are preserved. Raw price snapshots, detailed ledgers, atom matrices, checkpoints and caches are excluded. Restore/reacquire matching inputs and hashes before reproducing a run; current vendor data need not match historical snapshots. The selected archive is not a full reproducible data snapshot. Gmail notification credentials live outside the project in LOCALAPPDATA/2trading and are not included; configure fresh credentials after recovery. Existing task registrations and environment packages are not backed up.

## Verification and limits

Files were read without executing project code. Selected text and extracted Office/PDF text were checked using Gitleaks v8.30.1, known credential-value matching, and suspicious-code patterns. Findings in experiment comparison/input hashes were reviewed as non-credentials. Binary files listed in summary.json were not covered by text secret scanning. No whole-computer malware clearance or full-history audit is claimed.

`manifest.json` records exact source and uploaded SHA-256 plus Git blob IDs. `exclusions.csv` records excluded paths/reasons; directory entries represent excluded subtrees and are not file counts. Existing remote files outside selected scope may be inherited, but no local unpushed history is added. No raw secrets are recorded here.

This record describes a selected GitHub archive, not a USB or retained local backup. Original source folders are unchanged.
