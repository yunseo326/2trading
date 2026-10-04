# 실제 연구 진입 준비 — 2026-09-15

## 결정 상태

- 현재 S&P 500 유니버스: 사용자 확정. 실제 입력 생성 시 구성종목 목록과 기준일을 고정한다.
- 기존 Core v6 당일 Close/독립 lot/고정 20000·2000/10 lot 규칙 유지.
- 평가 기간: 사용자 확정 2015~2025 탐색·재검증. 이 범위 안 무작위 구간 평가는 IN_SAMPLE_RANDOM_REVALIDATION으로 표시한다.
- 사용자 수정 반영: 2015~2017 / 2018~2020 / 2021~2023 / 2024~2025 각 묶음에서 한 연도의 연속 몇개월을 뽑되 연속된 연도 선택은 금지한다. 기간 길이는 예시를 따른 초기 기본값 6개월이며 시작 월은 1~7월 중 무작위다.
- seed=20260915, 고정 결과는 experiments/profiles/random_revalidation_v2.json이다. 비교 전략마다 동일 구간을 사용하며 성과 확인 후 재추출하지 않는다. v1 연도 전체 선정은 사용자 규칙 수정으로 대체되었으며 이력만 보존한다.
- 각 블록은 독립 실행하며 준비기간은 지표 계산에만 사용한다. 초기 포지션은 비우고, 종료 미청산은 남긴다. 흩어진 날짜를 이어 붙여 하나의 백테스트로 만들지 않는다.
- 2015 이전 또는 2025 이후 별도 검증은 추후 진행한다. 특히 2026년은 기존 열람 기록이 있으므로 자동으로 미사용 OOS로 분류하지 않는다.
- 무료 공급자 조사·검증 우선, 요건 미충족 시 차단하고 목록 보존: 사용자 확정. 초기 결과는 FREE_PROVIDER_AUDIT.md 참조.
- Top 5% 지표: 사용자 확정 `TOP_5PCT_POSITIVE_PROFIT_SHARE_V1`. 완료 거래 중 양수 수익률 거래만 내림차순 정렬하고, `ceil(양수 거래 수 × 5%)`개의 수익률 합계를 모든 양수 거래 수익률 합계로 나눈다. 양수 거래가 없으면 null/N/A다. 고정 notional Core에서 수익률 비중은 달러 이익 비중과 같다. 이번 기준 검증의 단독 성공 판단에는 사용하지 않는다.
- 후보 판정: 사용자 확정 `HUMAN_REVIEW_NO_AUTOMATIC_PROMOTION_V1`. 비교표에서 기준 전략 대비 거래 수·수익률 분포·보유기간·미청산·집중도·고정 재검증 블록을 함께 보고 사람이 `HOLD`, `REJECT`, `CANDIDATE`를 결정한다. 초기에는 자동 승격·탈락 수치 기준을 적용하지 않는다.

## 구현한 경로

`strategy_evaluation/preflight.py`는 스냅샷 계약, 가격 유한성·양수·OHLC 순서,
분할계수, 평가/준비기간 캘린더, SPY 확보, 출처 검토 기록을 검사한다.
종목별 결측 세션·준비기간 관측 수는 coverage에 남기며 종목을 자동 제거하지 않는다.
실제 실행은 `storage.py`에서 검사 결과를 preflight.json에 저장하고 실패 시 DATA_BLOCKED로 보존한다.
이 검사는 공급자 문서 검토나 휴장일 캘린더 대조를 대신하지 않는다. manifest에 NYSE라고 쓰거나
provenance의 review_status를 VERIFIED로 바꾸는 것만으로 공급자 의미가 검증되는 것은 아니다.

입력 폴더의 provenance.json 필수 항목:
provider_source, extracted_at, raw_price_definition, split_adjustment_method,
calendar_source, calendar_version, verification_evidence, review_status.
verification_evidence에는 원본 응답·분할 전후 가격 대조·휴장/조기폐장 대조 근거를 남긴다.
실제 확보·검증을 수행한 뒤에만 review_status=VERIFIED로 기록한다.

```powershell
./run_research.ps1 --help
# 아래 모듈은 프로젝트 Python 환경에서 실행한다.
python -m strategy_evaluation.preflight --snapshot INPUT --start START --end END --output readiness.json
python -m strategy_evaluation.pilot_features --snapshot INPUT --destination NEW_INPUT --start START --end END
python -m strategy_evaluation run --definition NEW_INPUT/pilot_definition.json --snapshot NEW_INPUT
```

NEW_INPUT은 존재하지 않는 새 폴더여야 한다. 입력 가격·메타데이터를 복사하되 기존 피처를
덮지 않고 SMA20 기준 피처만 별도 생성한다. 원본 스냅샷에는 손대지 않는다.

## 기술 기준 전략과 검증 범위

- 피처: 현재 종가 / 최근 연속 20시장세션 종가 평균 - 1. 결측 세션을 건너뛰어 평균내지 않는다.
- 진입: 피처 > 0, 높은 피처 값 순서. 청산: 진입 5세션 후. 기본 Core 독립 lot 규칙.
- 관측일·정규장 종료 가용시각·피처 버전·원본 ID를 보존한다.
- 미래 가격을 바꿔도 이전 피처가 바뀌지 않는지, 기간을 잘라 계산해도 같은지 테스트했다.
- 합성 3티커(거래 2+SPY), 250세션 중 마지막 30세션 실행. 피처 준비 약 0.16초, 실행/저장 약 1.15초.
- 완료 거래 50건이 모두 5세션 보유, 종료 시 미청산 보존, 엔진 예외 없음.
- 실행: experiments/sma20_pipeline_pilot/20260915T111453_f2a4110f8a0a/.
- 기준 전략은 연산·기록 검증용이다. RMSE2보다 빠르다는 실측 비교나 실데이터 수익 검증은 아니다.

실제 Primary snapshot `6e377cef...eb22f`를 고정했다. 가격 1,451,980행, SPY 포함
501종목이며 FDXF/HONA는 공급자 가격 없음, HUBB는 공급자 OHLC 순서 위반으로 전체
종목을 예외 처리했다. 2025-03-03~08-29 전체 유니버스 SMA20 pilot은 완료 거래 250건,
5세션 보유, 미청산 10건, 가격 누락 0건으로 완료했다.

대표 전략은 TRENDBREAK_TREND를 AAPL/NVDA에 연결했다. 활성 Core 계약은 2015~2025
신호일 종가 단일 체결이며 매수 0.1% + 매도 0.1% 수수료를 적용한다. 완료 거래는
47건, 엔진 예외는 0건이다. next-open 실행은 과거 비교 이력으로만 보존하고 활성
프로필에서 제거했다. 장중 ATR stop과 슬리피지는 의도적으로 제외했다. 기존 stop 포함
전략을 Core 성과로 재분류하지 않는다.

## 다음 실험의 사전 기록

기존 hypothesis/changes/validation_plan/stage/parent_run_id를 사용한다.
validation_plan에는 사용 구간, 이미 열람한 구간 여부, 예정한 변형 목록, 기준 run,
채택/보류 판단 방법을 실행 전에 적는다. 이번 기술 검증은 수익률로 전략을 선택하지 않았다.
구간 선정 파일을 실험 정의의 validation_plan에 참조한다. 실제 데이터 준비 완료 전까지 대규모 탐색은 시작하지 않는다.

판정 결과는 run_config와 registry의 실행 완료 상태와 분리한다. `COMPLETED`는 실행 성공일 뿐 후보 채택을 뜻하지 않는다.
판정 메모에는 비교 기준 run_id, 확인한 지표, 예상과 달랐던 점, 최종 `HOLD`/`REJECT`/`CANDIDATE`를 남긴다.
