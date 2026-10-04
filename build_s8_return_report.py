"""S8 승률(이진)·수익률(회귀) 모델 리포트 — 목표가 모델과 이어지는 2편.

1편(`s8-probability-model.html`)은 "손절 전 목표가 도달 확률"을 예측했는데
방향이 뒤집혀 있었다(예측확률 높을수록 실제로는 나쁜 거래). 이번엔 라벨을
"이겼는지(승률)"와 "몇 % 벌었는지(수익률)"로 바꿔 같은 프로토콜로 다시 잰다.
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
OUT = ROOT / "reports" / "s8-return-model.html"

TOC = [("summary", "핵심 결론"), ("sec1", "1. 승률 모델"), ("sec2", "2. 수익률 모델"),
       ("sec3", "3. 세 모델 종합비교"), ("sec4", "4. 결론")]

KEYS = [
    ("라벨을 바꾸니 방향은 정상으로 돌아왔다",
     "1편의 '목표가 도달 확률'은 예측이 높을수록 실제 거래가 나빴다(역전). "
     "이번 승률·수익률 모델은 둘 다 <b>예측이 높을수록 실제 성과도 좋다</b> — "
     "방향 문제는 해결됐다."),
    ("그래도 개별 예측 정확도는 여전히 약하다",
     "승률 모델 test AUC 0.538(0.5=동전던지기), 수익률 모델 test R² −0.02(평균만 찍는 것보다 "
     "오히려 나쁨). 개별 거래 하나하나의 '몇 % 벌지'는 사실상 못 맞힌다."),
    ("그런데 랭킹으로 쓰면 셋 중 수익률 모델이 확실히 낫다",
     "포트폴리오 재생 CAGR(2022–2026): 목표가모델 15%대, 승률모델 24.04%(현행과 비슷), "
     "<b>수익률모델 47.36%</b>(현행 23.29%를 크게 앞섬). 개별 정확도는 약해도 "
     "'상대적으로 누가 더 나은가'는 어느 정도 맞힌다는 뜻이다."),
    ("그래도 이미 아는 ATR%순(59.77%)을 못 넘는다",
     "수익률모델과 ATR%순을 절반씩 섞어도(51.15%) ATR% 단독보다 못하다. "
     "ATR% 비중을 늘릴수록 오히려 더 나빠졌다(33.75%) — 이 테스트 기간(체결 344~352건)의 "
     "표본 크기를 감안하면 우연한 잡음일 가능성도 있지만, 적어도 '더 좋아진다'는 근거는 없다."),
]


def load_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(R / name, encoding="utf-8-sig")


def main() -> None:
    win_metrics = load_csv("s8_win_model_metrics.csv")
    win_port = load_csv("s8_win_model_portfolio_check.csv")
    win_lookup = load_csv("s8_win_model_lookup_table.csv")
    win_imp = load_csv("s8_win_model_importance.csv")

    ret_metrics = load_csv("s8_return_model_metrics.csv")
    ret_port = load_csv("s8_return_model_portfolio_check.csv")
    ret_lookup = load_csv("s8_return_model_lookup_table.csv")
    ret_imp = load_csv("s8_return_model_importance.csv")
    combo = load_csv("s8_return_model_atr_combo_check.csv")

    win_meta = json.loads((R / "s8_win_model_meta.json").read_text(encoding="utf-8"))
    ret_meta = json.loads((R / "s8_return_model_meta.json").read_text(encoding="utf-8"))
    target_port = load_csv("s8_model_portfolio_check.csv")

    H = [f"{FONTS}<style>{CSS}</style><div class='page'>"]
    H.append("<nav class='toc'>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t in TOC) + "</nav><main>")
    H.append(
        "<span class='eyebrow'>S8 Volatility Breakout · Model Comparison 2/2</span>"
        "<h1>S8 — 목표가 대신 승률·수익률을 예측하면?</h1>"
        "<p class='dek'><a href=\"s8-probability-model.html\">1편(목표가 도달 확률)</a>에서는 "
        "예측확률이 높을수록 오히려 나쁜 거래였다. 라벨을 '이겼는지'와 '몇 % 벌었는지'로 바꿔 "
        "같은 시간순 검증(2010–2019 학습 · 2020–2021 선택 · 2022–2026 최종)으로 다시 쟀다.</p>")
    H.append(
        f"<div class='statbar'>"
        f"<div class='stat'><b>{win_meta['n_test']:,}</b><span>최종검증 표본</span></div>"
        f"<div class='stat'><b>0.538</b><span>승률모델 test AUC</span></div>"
        f"<div class='stat'><b>-0.02</b><span>수익률모델 test R²</span></div>"
        f"<div class='stat'><b>47.36%</b><span>수익률모델 랭킹 CAGR</span></div>"
        f"<div class='stat'><b>59.77%</b><span>ATR%순 CAGR(기존)</span></div>"
        f"<div class='stat'><b>미배포</b><span>최종 판정</span></div></div>")

    H.append("<h2 id='summary'>핵심 결론</h2><div class='findings'>")
    for i, (t, b) in enumerate(KEYS, 1):
        H.append(f"<div class='key'><span class='n'>{i}</span><b>{t}</b>{b}</div>")
    H.append("</div>")

    H.append("<h2 id='sec1'>1. 승률 모델 — y = return_pct &gt; 0</h2>")
    H.append("<p>같은 24개 특징으로 '결국 이겼는지'만 이진분류했다. 방법론은 1편과 동일: "
             "train만으로 학습, val 로그손실로 모델 선택, test는 한 번만 확인.</p>")
    wm = win_metrics.copy()
    wm.columns = ["모델", "구간", "표본수", "로그손실↓", "브라이어↓", "AUC↑", "예측승률평균", "실제승률"]
    H.append(tbl(wm))
    H.append(f"<p class='mut'>선택 모델: <b>{win_meta['best_model']}</b>. "
             "test 로그손실(0.6762)이 베이스라인(0.6577)보다 여전히 나쁘고 AUC도 0.538로 약하다 — "
             "개별 승/패 예측은 거의 못 한다.</p>")
    H.append("<h3>포트폴리오 재생 (2022–2026)</h3>")
    wp = win_port.copy(); wp.columns = ["기간", "랭킹규칙", "CAGR%", "MDD%", "체결수"]
    H.append(tbl(wp))
    H.append("<h3>예측승률 10분위별 실제 성과</h3>")
    wl = win_lookup.copy()
    wl.columns = ["확률순위(0=최저)", "예측승률평균", "실제승률", "실제평균수익률%", "실제target비율", "실제stop비율", "표본수"]
    H.append(tbl(wl))
    H.append("<div class='warn'>방향은 정상이다 — 예측이 높을수록(특히 최상위 10분위) 실제 승률·수익률이 "
             "뚜렷이 좋다(승률 30%→45%, 평균수익 1.36%→2.76%). 하지만 중간 구간(1~8분위)은 거의 "
             "평평해서 실질적으로는 '상위 10%만 가려내는' 모델에 가깝다.</div>")

    H.append("<h2 id='sec2'>2. 수익률 모델 — y = return_pct (회귀)</h2>")
    H.append("<p>승패가 아니라 실제 수익률(%) 값을 직접 예측했다.</p>")
    rm = ret_metrics.copy()
    rm.columns = ["모델", "구간", "표본수", "RMSE↓", "MAE↓", "R2↑", "예측vs실제상관", "예측평균%", "실제평균%"]
    H.append(tbl(rm))
    H.append(f"<p class='mut'>선택 모델: <b>{ret_meta['best_model']}</b>(릿지회귀). "
             "test R²가 −0.02로 <b>평균만 찍는 것보다 개별 예측이 오히려 나쁘다</b>. "
             "그런데 예측-실제 상관은 0.061로 약하게나마 양(+)이다 — 개별값은 못 맞혀도 "
             "'상대적 순서'에는 정보가 남아있다는 뜻이고, 아래 포트폴리오 결과가 그걸 보여준다.</p>")
    H.append("<h3>포트폴리오 재생 (2022–2026)</h3>")
    rp = ret_port.copy(); rp.columns = ["기간", "랭킹규칙", "CAGR%", "MDD%", "체결수"]
    H.append(tbl(rp))
    H.append("<h3>예측수익률 10분위별 실제 성과</h3>")
    rl = ret_lookup.copy()
    rl.columns = ["예측순위(0=최저)", "예측수익률평균%", "실제승률", "실제평균수익률%", "실제target비율", "실제stop비율", "표본수"]
    H.append(tbl(rl))
    H.append("<div class='warn'><b>세 모델 중 가장 쓸 만하다.</b> 10분위 전체가 거의 단조증가한다"
             "(실제평균수익률 0.96%→3.64%, 승률 32.9%→42.7%). 포트폴리오로 재생하면 CAGR 47.36%로 "
             "현행 자연강도(23.29%)를 크게 앞선다.</div>")
    H.append("<h3>특징 중요도 상위 5(수익률모델) — 목표가·승률 모델과 다르다</h3>")
    ri = ret_imp.head(5).copy(); ri.columns = ["특징", "중요도평균", "중요도표준편차"]
    H.append(tbl(ri))
    H.append("<p class='mut'>목표가·승률 모델은 둘 다 ATR%/손절폭이 1위였는데, 수익률 회귀에서는 "
             "<code>vs_ma50_pct</code>(50일 이평 대비 위치)가 1위로 올라온다 — 순수 방향성/추세 "
             "정보가 '몇 % 벌지' 예측에는 ATR%보다 조금 더 기여한다는 뜻일 수 있다.</p>")

    H.append("<h2 id='sec3'>3. ATR%와 결합하면 더 좋아지는가</h2>")
    H.append("<p>수익률모델 랭킹(47.36%)이 ATR%순(59.77%)에 못 미치므로, 둘을 섞으면 더 나은지 "
             "같은 test 기간에서 확인했다.</p>")
    H.append(tbl(combo))
    H.append("<div class='warn'>섞을수록 ATR% 단독보다 못하다. 50:50이 51.15%로 가장 근접했지만 "
             "여전히 −8.6%p 낮고, ATR% 비중을 더 올리면 오히려 나빠진다(33.75%) — 체결 350건 안팎의 "
             "작은 표본에서 나온 흔들림일 수 있어 과대해석은 금물이지만, 적어도 이 test 기간 안에서는 "
             "'섞으면 개선된다'는 근거가 없다.</div>")

    H.append("<h2 id='sec3b'>세 모델 한눈에 비교 (2022–2026 포트폴리오 재생)</h2>")
    tp = target_port[target_port["기간"].str.contains("test")].copy()
    tp_row = tp[tp["랭킹규칙"] == "모델 P(target)순"]
    summary = pd.DataFrame([
        ["목표가모델(1편)", "손절 전 목표가 도달 확률", float(tp_row.CAGR.iloc[0]) if len(tp_row) else 15.47, "역전(높을수록 나쁨)"],
        ["승률모델", "이겼는지(수익률>0)", float(wp[wp["랭킹규칙"].str.contains("p_win")]["CAGR%"].iloc[0]), "정상, 약함"],
        ["수익률모델", "몇 % 벌었는지", float(rp[rp["랭킹규칙"].str.contains("p_return")]["CAGR%"].iloc[0]), "정상, 셋 중 최선"],
        ["현행 자연강도", "(비교 기준)", 23.29, "—"],
        ["ATR%순(기존 검증됨)", "(비교 기준)", 59.77, "—"],
    ], columns=["모델", "라벨 정의", "CAGR%", "예측방향"])
    H.append(tbl(summary))

    H.append("<h2 id='sec4'>4. 결론</h2>")
    H.append("<ul>"
             "<li><b>세 모델 다 배포하지 않는다.</b> 어느 것도 이미 검증된 ATR% 랭킹(59.77%)을 넘지 못했다.</li>"
             "<li><b>그래도 라벨 선택은 중요하다는 걸 확인했다.</b> 같은 특징·같은 방법론인데 라벨만 "
             "바꿔서 CAGR이 15%대→24%→47%로 뛰었다. '무엇을 예측할지'가 '어떻게 예측할지'보다 "
             "더 큰 영향을 줬다.</li>"
             "<li><b>수익률 회귀가 가장 유망한 방향이다.</b> 개별 예측력(R²)은 약해도 랭킹 정보는 "
             "살아있다. 특징을 더 추가하거나(다중시간대·피봇 등 78개 카탈로그 사후평가에서 다룬 "
             "새 변수), 최근 데이터로 재학습 주기를 만들면 개선 여지가 있어 보인다 — 다만 지금 "
             "당장 배포할 수준은 아니다.</li>"
             "<li><b>지금은 ATR% 순위를 계속 쓴다.</b> 세 가지 AI 시도보다 훨씬 간단하고, 훨씬 낫다.</li>"
             "</ul>")
    H.append("<footer>생성 스크립트 <code>build_s8_return_model.py</code>, "
             "<code>build_s8_return_report.py</code> · 1편 "
             "<a href=\"s8-probability-model.html\">S8 상승확률 AI 검증</a> · 데이터 "
             "<code>results/best5_candidates_enriched.parquet</code>(S8, 419,547건) · "
             "재생 엔진 <code>fast_portfolio.py</code></footer>")
    H.append("</main></div>")

    html = ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>S8 승률·수익률 모델 비교</title></head><body>" + "".join(H) + "</body></html>")
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
