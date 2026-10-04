# 과거 코드 보존

`legacy_sources_<해시>.zip`과 같은 이름의 JSON은 통합 이전 연구/운영 소스와 SHA-256 기록이다.
`source_inventory.csv`는 원래 경로·역할·보관본 위치를 연결한다.

기존 파일을 삭제하거나 옮기지 않았다. 일일 운영과 과거 결과 복원이 기존 import·상대경로를 사용하기 때문이다.
보관본은 원래 workspace 루트에 복원하고 해당 시점 입력과 의존성을 확보해야 재생할 수 있다.
새 Core 연구의 실행 경로는 `python -m strategy_evaluation`이다.
과거 전략/버전/조합/결과/매매일지는 `experiments/legacy_catalog.csv`에서 조회한다.
