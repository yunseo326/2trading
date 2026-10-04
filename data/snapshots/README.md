# snapshots — 고정 Core 입력

각 hash 폴더는 한 번 고정된 가격·세션·종목 메타데이터 묶음이다.

필수 계약:

| 파일 | 역할 |
| --- | --- |
| `manifest.json` | 유니버스, 공급자, 가격 기준, 예외 파일 선언 |
| `sessions.csv` | NYSE 세션과 시간대가 포함된 종가 시각 |
| `securities.csv` | ticker, listing date와 출처 |
| `prices.parquet/csv` | raw와 split-adjusted OHLC, split 정보 |
| `features.parquet/csv` | 선택적 Core 피처와 `available_at` |

pipeline은 profile의 `snapshot_manifest_sha256`과 실제 manifest 해시가 다르면 실행을 거부한다. 공식 표기는 거래대상 500종목과 별도 SPY 벤치마크다. snapshot hash 폴더를 직접 고쳐 기존 run 의미를 바꾸지 않는다.
