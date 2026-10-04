# Full-universe post-hoc expansion

완료된 167종목 Strategy/Atom 부모 run 두 개를 보존하고 공통 여집합 333종목만 계산한다.
합집합 500종목의 거래 원장, 재계산 요약, shard 출처, AI 데이터 안내를 versioned run으로 저장한다.
전체 333종목 계산은 `--definition`에서만 시작한다.

```powershell
.\run_posthoc_all_universe.ps1 --preflight experiments/profiles/posthoc_all_universe_v1.json
.\run_posthoc_all_universe.ps1 --definition experiments/profiles/posthoc_all_universe_v1.json
.\run_posthoc_all_universe.ps1 --status-run experiments/posthoc_all_universe_runs/<run_id>
.\run_posthoc_all_universe.ps1 --verify-run experiments/posthoc_all_universe_runs/<run_id>
```

해석 기준: [POSTHOC_ALL_UNIVERSE_DATA_GUIDE.md](../../docs/strategy_evaluation/POSTHOC_ALL_UNIVERSE_DATA_GUIDE.md).
