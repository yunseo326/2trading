# pipelines — 연구 전체 연결 설정

pipeline JSON은 “무슨 데이터에서 어떤 atom과 전략을 실행하고 무엇과 비교할지”를 정의한다. Notion 대응 역할은 formal experiment config다.

## 필드

```json
{
  "pipeline_id": "research_name",
  "snapshot_profile": "experiments/profiles/atom_universe_v1.json",
  "atom_requirements": [
    {"id": "donchian20_breakout", "family": "basic"}
  ],
  "strategy_definition": "experiments/strategies/my_strategy.json",
  "analysis": {
    "mode": "compare",
    "baseline_run_id": "명시적 Core run ID"
  },
  "output_root": "experiments/pipeline_runs"
}
```

| 필드 | 의미 |
| --- | --- |
| `pipeline_id` | 연구 묶음의 안정적인 이름 |
| `snapshot_profile` | 스냅샷·기간·유니버스 계약 |
| `atom_requirements` | 필요한 ID와 `basic/expanded/panel` family |
| `strategy_definition` | 경로가 주입되지 않은 전략 JSON |
| `analysis.mode` | `self` 또는 `compare` |
| `baseline_run_id` | compare가 사용할 유일한 Core 기준 run |
| `output_root` | 상위 manifest/analysis 저장 위치 |

같은 family의 여러 atom은 `{"family":"basic","atoms":["A","B"]}`처럼 묶어도 된다. compare인데 baseline이 없으면 실행을 거부한다.

요청한 항목이 모두 wide boolean/숫자 컬럼인 family는 pipeline이 Core 입력에 `wide`만
주입하고 빈 sparse `atoms` 목록은 만들지 않는다. sparse event와 wide 컬럼을 함께
요청한 경우에만 두 입력이 같이 주입된다.

실행:

```powershell
./run_research.ps1 pipeline --definition experiments/pipelines/<name>.json
```

공통 계약 backlog 전체 실행 후 검증·거래 분석:

```powershell
./analyze_common_contract_backlog.ps1
```

이 명령은 backlog 52개와 A1/S8 참고 run의 최신 완료 실행을 검증하고
`results/common_contract_analysis/<UTC시각>/`에 HTML·CSV·JSON을 만든다. NAV·CAGR·MDD·Sharpe는
계산하지 않는다.

예제는 `a1_donchian20_baseline.json`, `a1_bollinger_confirmation.json`을 참고한다.
