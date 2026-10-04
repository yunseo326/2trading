# data — 공식 연구 입력과 공급자 감사

Notion 대응 역할: `data/raw/`와 실행용 immutable processed input. 현재 실제 구조를 억지로 raw/processed로 복사하지 않는다.

| 경로 | 역할 |
| --- | --- |
| `snapshots/` | Core가 읽는 내용 해시 기반 고정 입력 |
| `snapshot_staging/` | 검증·고정 전 준비 입력 |
| `provider_audit/` | 공급자·가격·캘린더 품질 검토 기록 |

공식 pipeline은 `experiments/profiles/*.json`이 가리키는 `snapshots/<hash>/`만 사용한다. 완료 snapshot을 소급 수정하지 않으며 변경 입력은 새 hash로 만든다. 상장폐지·티커 변경·누락값을 임의 보정하지 않고 예외로 남긴다.

기존 `cache/`는 일일 운영과 과거 연구의 재사용 캐시이며 자동으로 공식 snapshot이 되지 않는다.
