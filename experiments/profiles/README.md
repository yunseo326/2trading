# profiles — 공통 데이터·평가 프로필

Notion 대응 역할: validation/data version 설정.

`atom_universe_v1.json`은 공식 atom 생성의 스냅샷, manifest 해시, 거래대상 500종목, 평가 기간, 가용시각과 예외 정책을 고정한다. pipeline은 profile을 읽지만 profile을 실행 중 수정하지 않는다.

전략별 진입·청산·비용은 `strategies/`에, 연구 연결과 baseline은 `pipelines/`에 둔다. 데이터 또는 평가 계약을 바꾸면 새 profile/version으로 만들고 기존 run과 직접 비교 가능한지 다시 판단한다.

`atom_posthoc_v1.json`은 catalog 181개 선택자와 공통 사후분석 계약을 고정한다.
`atom_posthoc_smoke_v1.json`은 같은 계약에서 지정 6개 atom만 선택한다. 둘의 분석 기간,
horizon, seed, 모델, 최소 표본, bootstrap과 규칙 탐색 설정은 동일하다.

`atom_posthoc_v2.json`은 V1에서 `COMMON_FEATURES_ONLY`였던 175개 selector만 고정하고,
`atom_posthoc_feature_map_v2.json`의 원 저장 native feature lineage를 사용한다.
`atom_posthoc_smoke_v2.json`은 basic/channel/state/중복/external/panel 대표 12개를 같은
1·5·20세션 계약으로 실행한다. V2는 V1 profile과 run을 수정하지 않는다.

`strategy_exit_posthoc_pilot_v1.json`은 저장된 single-name 매수 신호를 유지하면서 500개 중
seed/hash로 고정한 정확히 167개 거래대상에 원 stop, 1·2·3R 목표, 전략 고유 exit signal을
적용한다. `strategy_exit_posthoc_smoke_v1.json`은 일반 추세형, 맞춤 평균회귀형, 고유 exit와
5세션 제한형 세 전략만 확인한다. SPY는 벤치마크이며 선별·거래 대상이 아니다.

`atom_exit_posthoc_v1.json`은 canonical 181개 selector 전체를 확인하는 감사용 profile이다.
실제 “나머지 atom” 실행에는 앞선 external composite 전략의 component 63개를 제외한
`atom_exit_posthoc_remaining_v1.json`을 사용한다. 이 profile은 118개/354단위이며 독립 sparse
매수 event 18개를 실행하고 나머지 100개를 사유와 함께 명시 차단한다.
`atom_exit_posthoc_smoke_v1.json`은 네 실행 유형과 한 차단 유형을 확인한다.

`posthoc_all_universe_v1.json`은 완료된 Strategy 28개/Atom 118개 부모 run의 공통
167종목을 재사용하고 나머지 333종목만 계산하는 전체 500종목 확장 profile이다.
