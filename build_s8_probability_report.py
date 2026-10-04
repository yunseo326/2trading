"""S8 변동성 돌파 — 목표가 도달 확률 모델 리포트.

디자인 시스템은 `build_journal_analysis_report.py`에서 그대로 가져온다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from report_design import CSS, FONTS, tbl

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"
OUT = ROOT / "reports" / "s8-probability-model.html"

TOC = [("summary", "핵심 결론"), ("sec1", "1. 무엇을 예측했나"), ("sec2", "2. 성능"),
       ("sec3", "3. 보정·중요도"), ("sec4", "4. 포트폴리오 대조"), ("sec5", "5. 결론")]

KEYS = [
    ("모델은 진짜 미래(2022–2026)에서 아무것도 못 맞힌다",
     "test 구간 로그손실이 로지스틱회귀 0.9006, 그래디언트부스팅 0.9349로 "
     "<b>특징 없이 과거 비율만 찍는 베이스라인(0.8931)보다 나쁘다</b>. "
     "stop_distance_pct(사실상 ATR%와 동일값, 상관 0.958)를 빼도 결과는 같다(0.9137). "
     "val 구간에서는 그래디언트부스팅이 좋아 보였지만 test에서 무너졌다 — 전형적인 과적합."),
    ("예측확률을 그대로 랭킹에 쓰면 이미 검증된 방법보다 훨씬 나쁘다",
     "모델의 P(target)를 랭킹 점수로 2022–2026을 재생하면 CAGR 14.64~15.47%인데, "
     "이미 검증된 ATR%순은 같은 기간 <b>59.77%</b>다. 이 모델을 실전에 썼다면 손해였다."),
    ("이유는 P(target)와 '좋은 거래'가 반대 방향이기 때문이다",
     "예측확률 최하위 10분위가 오히려 실제 승률(45%)·평균수익(3.1~3.4%)이 가장 높고, "
     "최상위 10분위가 가장 낮다(승률 29~32%, 평균수익 0.9~1.0%). "
     "ATR%가 큰(변동성 큰) 신호일수록 목표가에 '먼저' 닿을 확률은 낮지만, "
     "일단 손절만 피하면 훨씬 크게 번다 — 이미 알고 있던 비대칭 구조와 정확히 같은 그림이다."),
    ("결론 — 이 정의의 '상승확률 AI'는 배포하지 않는다",
     "'손절 전 목표가 도달 확률'은 직관과 달리 '좋은 거래일 확률'의 반대에 가깝다. "
     "지금 쓰는 ATR% 순위가 이미 이 데이터로 만들 수 있는 어떤 확률 모델보다 낫다."),
]


def load_variant(suffix: str) -> dict:
    meta = json.loads((R / f"s8_model_meta{suffix}.json").read_text(encoding="utf-8"))
    return {
        "meta": meta,
        "metrics": pd.read_csv(R / f"s8_model_metrics{suffix}.csv", encoding="utf-8-sig"),
        "calibration": pd.read_csv(R / f"s8_model_calibration{suffix}.csv", encoding="utf-8-sig"),
        "importance": pd.read_csv(R / f"s8_model_importance{suffix}.csv", encoding="utf-8-sig"),
        "portfolio": pd.read_csv(R / f"s8_model_portfolio_check{suffix}.csv", encoding="utf-8-sig"),
        "lookup": pd.read_csv(R / f"s8_model_lookup_table{suffix}.csv", encoding="utf-8-sig"),
    }


FEATURE_KO = {
    "atr_pct": "ATR%(변동성)", "selection_score": "돌파강도(자연강도)", "stop_distance_pct": "손절폭%",
    "vs_ma50_pct": "MA50 대비 위치", "vs_ma200_pct": "MA200 대비 위치", "ret_20d": "직전20일 수익률",
    "ret_60d": "직전60일 수익률", "ret_252d": "직전252일 수익률", "vol_ratio": "거래량비",
    "dollar_vol_20d": "20일 거래대금", "dist_52w_high_pct": "52주 고점과의 거리",
    "breadth_ma200": "시장폭(MA200 상회%)", "mkt_ret_20d": "시장 20일 수익률",
    "mkt_ret_60d": "시장 60일 수익률", "breadth_ma200_chg20": "시장폭 20일 변화",
    "rsi_14": "RSI14", "days_since_earnings": "실적발표 경과일", "cloud_pos_pct": "구름대 위치",
    "tenkan_kijun_diff_pct": "전환-기준선 차이", "dist_to_resistance_pct": "저항까지 거리",
    "dist_to_support_pct": "지지까지 거리", "fib_pct": "피보나치 위치", "month": "월", "day_of_week": "요일",
    "sector": "섹터", "price_vs_cloud": "구름대 대비 위치", "tenkan_kijun_state": "전환·기준선 상태",
    "near_double_bottom": "더블바텀 근접", "near_double_top": "더블탑 근접", "above_ma200": "MA200 상회",
}


def ko_metrics(m: pd.DataFrame) -> pd.DataFrame:
    m = m.copy()
    m.columns = ["모델", "구간", "표본수", "로그손실↓", "브라이어(target)↓", "P(target) 예측평균", "P(target) 실제평균"]
    return m


def ko_importance(i: pd.DataFrame, n: int = 12) -> pd.DataFrame:
    i = i.head(n).copy()
    i["특징"] = i["특징"].map(lambda x: FEATURE_KO.get(x, x))
    i.columns = ["특징", "중요도(로그손실 악화폭)", "표준편차"]
    return i.round(5)


def main() -> None:
    full = load_variant("")
    nostop = load_variant("_nostop")

    H = [f"{FONTS}<style>{CSS}</style><div class='page'>"]
    H.append("<nav class='toc'>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t in TOC) + "</nav><main>")
    H.append(
        "<span class='eyebrow'>S8 Volatility Breakout · Probability Model</span>"
        "<h1>S8 변동성 돌파 — 상승확률 AI, 실제로 되는가</h1>"
        "<p class='dek'>같은 날 움직임 패턴을 보고 '손절 전에 목표가에 먼저 닿을 확률'을 예측하는 "
        "분류 모델을 만들어 2010~2019 학습·2020~2021 선택·2022~2026 최종검증으로 채점했다.</p>")
    m0 = full["meta"]
    H.append(
        f"<div class='statbar'>"
        f"<div class='stat'><b>{m0['n_train']:,}</b><span>학습표본</span></div>"
        f"<div class='stat'><b>{m0['n_val']:,}</b><span>모델선택표본</span></div>"
        f"<div class='stat'><b>{m0['n_test']:,}</b><span>최종검증표본(2022-2026)</span></div>"
        f"<div class='stat'><b>3종</b><span>결과 클래스(target/stop/horizon)</span></div>"
        f"<div class='stat'><b>0.90</b><span>test 로그손실(베이스라인 0.89)</span></div>"
        f"<div class='stat'><b>미배포</b><span>최종 판정</span></div></div>")

    H.append("<h2 id='summary'>핵심 결론</h2><div class='findings'>")
    for i, (t, b) in enumerate(KEYS, 1):
        H.append(f"<div class='key'><span class='n'>{i}</span><b>{t}</b>{b}</div>")
    H.append("</div>")

    H.append("<h2 id='sec1'>1. 무엇을 예측했나</h2>")
    H.append("<p>S8 신호는 진입과 동시에 손절가·목표가가 확정된다(진입가 ± ATR 배수). "
             "그래서 모든 거래는 정확히 셋 중 하나로 끝난다.</p>")
    outcomes = pd.DataFrame([
        ["target", "손절 전 목표가 도달", "100%(정의상)", "39,822건(9.5%)"],
        ["stop", "목표 전 손절가 도달", "0%(정의상)", "237,156건(56.5%)"],
        ["horizon", "60거래일 안에 둘 다 없음 → 종가청산", "89.4%", "142,569건(34.0%)"],
    ], columns=["결과", "의미", "실제 승률", "전체 419,547건 중 비중"])
    H.append(tbl(outcomes))
    H.append("<p class='mut'>horizon 청산도 대부분 이긴다. 그래서 '상승확률'을 P(target) 하나로만 "
             "읽으면 안 되고, 항상 P(stop)·실제 승률과 같이 봐야 한다.</p>")
    H.append("<p>입력 특징은 신호 시점에 이미 아는 것만 썼다 — ATR%, 손절폭%, 이동평균·52주 고점 대비 위치, "
             "RSI, 일목구름, 저항·지지까지 거리, 피보나치 위치, 시장 전체 상태(시장폭·시장수익률), 섹터, "
             "요일·월 등 24개. entry_price·exit_price·return_pct·exit_reason처럼 결과를 담은 열은 "
             "전부 제외했다. 시간순으로만 나눴다 — 무작위 섞기 교차검증을 쓰면 같은 티커의 겹치는 거래끼리 "
             "미래 정보가 새어 들어간다.</p>")

    H.append("<h2 id='sec2'>2. 성능 — 두 모델 다 베이스라인을 못 이긴다</h2>")
    H.append("<h3>전체 특징(ATR% 포함)</h3>")
    H.append(tbl(ko_metrics(full["metrics"])))
    H.append("<div class='warn'>그래디언트부스팅은 train 0.7484에서 test 0.9349로 크게 벌어진다 — "
             "학습 데이터 특유의 패턴을 외운 전형적인 과적합이다. 로지스틱회귀는 덜하지만 "
             "test 0.9006으로 여전히 <b>특징 없이 과거 비율만 찍는 베이스라인(0.8931)보다 나쁘다.</b> "
             "val 로그손실로 고른 모델(로지스틱회귀)조차 이렇다.</div>")
    H.append("<h3>ATR%·손절폭 계열을 전부 뺀 '순수 움직임' 버전</h3>")
    H.append("<p>ATR%와 손절폭%(stop_distance_pct)는 상관계수 0.958로 사실상 같은 값이다. "
             "이 둘을 빼면 남는 특징들(추세·과매수·거리 지표 등 '진짜 움직임 패턴')만으로 무엇을 "
             "예측할 수 있는지 별도로 확인했다.</p>")
    H.append(tbl(ko_metrics(nostop["metrics"])))
    H.append("<p class='mut'>결과는 같다 — test 0.9137로 여전히 베이스라인보다 나쁘다. "
             "즉 이 데이터에서 신뢰할 수 있는 유일한 신호는 ATR% 계열이었고, 그것만 빼면 "
             "남는 특징들은 표본 밖에서 쓸 만한 예측력이 없다.</p>")

    H.append("<h2 id='sec3'>3. 보정 곡선과 특징 중요도</h2>")
    H.append("<p>보정 곡선은 예측확률 10분위 구간별로 '모델이 말한 확률'과 '실제로 일어난 비율'을 "
             "나란히 보여준다. 완벽하면 두 열이 같아야 한다.</p>")
    cal = full["calibration"].copy()
    cal.columns = ["예측확률구간", "예측평균", "실제빈도", "표본수"]
    H.append(tbl(cal))
    H.append("<p class='mut'>방향은 맞다(예측이 오르면 실제도 오른다) — 하지만 상위 구간에서 모델이 "
             "실제보다 과신한다(예측 0.23 vs 실제 0.18). 그래도 로그손실이 베이스라인을 못 이기는 "
             "이유는 이 과신 때문만이 아니라, 아래 4절에서 보듯 P(target) 자체의 방향성 문제다.</p>")
    H.append("<h3>특징 중요도(순열, test 기준) — 전체 특징</h3>")
    H.append(tbl(ko_importance(full["importance"])))
    H.append("<h3>특징 중요도 — ATR% 계열 제외</h3>")
    H.append(tbl(ko_importance(nostop["importance"])))
    H.append("<p class='mut'>ATR%를 빼도 결국 ATR%와 상관관계가 있는 특징들(52주 고점 거리, "
             "MA 대비 위치)이 상위를 채운다 — 독립적인 새 신호가 아니라 ATR%의 그림자다.</p>")

    H.append("<h2 id='sec4'>4. 포트폴리오로 재생하면 — 결정적 대조</h2>")
    H.append("<p>개별 거래 정확도보다 중요한 건 이 확률을 실제 랭킹에 쓰면 어떻게 되는가다. "
             "P(target)을 같은 날 후보의 선택 점수로 써서(cap10·10%) 2022~2026을 재생하고, "
             "이미 검증된 ATR%순·현행 자연강도와 나란히 비교했다.</p>")
    port = pd.concat([full["portfolio"], nostop["portfolio"].iloc[[-1]].assign(랭킹규칙="모델 P(target)순(ATR%제외버전)")])
    port.columns = ["기간", "랭킹규칙", "CAGR%", "MDD%", "체결수"]
    H.append(tbl(port))
    H.append("<div class='warn'><b>모델의 확률을 그대로 랭킹에 쓰면 이미 있는 방법보다 훨씬 나쁘다.</b> "
             "ATR%순 59.77%, 현행 자연강도 23.29% 대비 모델 P(target)순은 14.64~15.47%다. "
             "이 AI를 그대로 배포했다면 이미 알고 있던 규칙보다 못한 선택을 하게 됐을 것이다.</div>")
    H.append("<h3>예측확률 10분위별 실제 성과 — 역설이 드러나는 지점</h3>")
    lk = full["lookup"].copy()
    lk.columns = ["확률순위(0=최저)", "예측P(target)평균", "예측P(stop)평균", "실제target비율",
                 "실제stop비율", "실제승률", "평균수익률%", "표본수"]
    H.append(tbl(lk))
    H.append("<div class='warn'><b>가장 중요한 결과.</b> 예측확률이 가장 낮은 10분위(0번)가 오히려 "
             "실제 승률 45%·평균수익 3.1%로 가장 좋고, 가장 높은 10분위(9번)가 승률 29%·평균수익 0.9%로 "
             "가장 나쁘다 — 모델의 P(target)와 실제 거래 품질이 <b>반대 방향</b>이다. "
             "이유는 P(target)가 낮은 쪽이 P(stop)도 낮다는 데 있다(37% vs 58~70%) — "
             "즉 변동성이 큰(ATR% 높은) 신호는 정해진 목표가에 '먼저' 도달하는 좁은 의미의 경주에서는 "
             "불리하지만, 그 대신 손절도 덜 맞고 크게 벌 때 훨씬 크게 번다. '목표가 도달 확률'은 "
             "결국 손익비(RR)가 클수록 낮아지는 산술적 성질이 강해서, 좋은 거래를 찾는 지표로 "
             "쓰기에는 방향이 틀렸다.</div>")

    H.append("<h2 id='sec5'>5. 결론</h2>")
    H.append("<ul>"
             "<li><b>이 정의('손절 전 목표가 도달 확률')의 AI는 배포하지 않는다.</b> "
             "표본 밖 로그손실이 베이스라인보다 나쁘고, 랭킹으로 쓰면 이미 검증된 ATR%순보다 "
             "CAGR이 45%p 가까이 낮다.</li>"
             "<li><b>근본 원인은 라벨 정의다.</b> '목표가에 먼저 닿을 확률'은 손익비가 큰(변동성이 큰) "
             "좋은 거래일수록 오히려 낮게 나오는 구조적 성질이 있다. 원인은 모델링 기법이 아니라 "
             "질문 자체에 있다.</li>"
             "<li><b>대안이 이미 있고 이게 낫다.</b> 지난 사후평가에서 검증한 <b>ATR% 내림차순 선택</b>이 "
             "이 리포트가 시도한 어떤 확률 모델보다 훨씬 좋은 성과를 낸다. 새 AI를 얹기보다 "
             "이미 배포한 규칙을 신뢰하는 편이 낫다.</li>"
             "<li><b>그래도 '확률'이 필요하다면</b>, 라벨을 'return_pct &gt; 0'(단순 승리)으로 바꾸거나, "
             "차라리 ATR% 백분위 자체를 '강도 점수'로 보여주는 쪽을 제안한다 — 이미 검증됐고 "
             "방향이 직관과 일치한다(높을수록 좋다). <b>실제로 승률·수익률 라벨로 다시 만들어 "
             "비교했다 → <a href=\"s8-return-model.html\">2편: S8 승률·수익률 모델 비교</a>.</b></li></ul>")
    H.append("<footer>생성 스크립트 <code>build_s8_probability_model.py</code>"
             "(<code>--exclude stop_distance_pct --suffix _nostop</code>로 두 번째 변형 생성), "
             "<code>build_s8_probability_report.py</code> · 데이터 "
             "<code>results/best5_candidates_enriched.parquet</code>(S8, 419,547건) · "
             "재생 엔진 <code>fast_portfolio.py</code></footer>")
    H.append("</main></div>")

    html = ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>S8 상승확률 AI 검증</title></head><body>" + "".join(H) + "</body></html>")
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
