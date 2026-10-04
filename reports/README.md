# reports — 사람용 교차 실행 보고서와 시스템 변경 기록

3줄 요약:

- 이 폴더는 여러 run을 묶은 설명·비교 보고서와 과거 HTML을 보관한다.
- pipeline 한 번의 공식 분석 보고서는 `experiments/pipeline_runs/<id>/analysis/analysis_report.html`에 있다.
- 보고서는 파생 결과이며 manifest·config·거래 원장을 대체하지 않는다.

Notion 대응 역할: `reports/`.

## 파일 구분

| 종류 | 위치 | 의미 |
| --- | --- | --- |
| 실행 한 건 분석 | `experiments/pipeline_runs/<id>/analysis/` | 공식 거래·보유기간 분석 |
| 여러 실행 비교/설명 | `reports/*.md`, `reports/*.html` | 사람이 읽는 파생 보고서 |
| 시스템 변경 | `reports/SYSTEM_CHANGES.md` | 구조·개념·사용법 변경 기록 |
| 기존 일일 운영 화면 | 기존 dashboard HTML | 공식 신규 pipeline 결과와 별도 |

## 보고서 사용 규칙

- 먼저 pipeline manifest와 `comparison_status`를 확인한다.
- `NON_COMPARABLE` 실행의 우열을 보고서에서 판정하지 않는다.
- 거래 사례를 설명하려면 Core 원장까지 확인한다.
- HTML 생성·게시·GitHub Pages 배포는 사용자가 요청하거나 승인했을 때만 한다.
- 모든 pipeline마다 별도 교차 실행 보고서를 만들 필요는 없다.
