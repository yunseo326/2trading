# S8 공통계약 사후분석

완료된 S8 Core 거래원장을 기준으로 실제 체결된 거래의 수익 집중도와 신호일 종가 시점의
조건을 분석한다. 기존 pipeline/Core run은 수정하지 않으며 각 실행은 새 하위 폴더에 보존한다.

```powershell
$python = "$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"
$env:PYTHONPATH = ".runtime_pkgs;."
& $python -B analyze_s8_posthoc.py
```

이 분석은 전체 2015–2025 결과를 확인한 뒤 같은 표본에서 조건을 찾는 사후 탐색이다. 조건
조합은 최소 100거래만 남기지만 다중 탐색 편향을 제거하지 않는다. 결과를 신규 진입 필터로
사용하려면 별도 시간순 OOS pipeline을 사전에 정의해 재검증해야 한다.
