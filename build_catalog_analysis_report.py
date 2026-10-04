"""78개 전략 카탈로그 사후평가 리포트 생성.

디자인 시스템(CSS·표·계열 색상 점)은 `build_journal_analysis_report.py`에서
그대로 가져와 두 리포트가 한 세트로 보이게 한다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from report_design import CSS, FONTS, esc, tbl

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"
OUT = ROOT / "reports" / "best5-catalog-analysis.html"

TOC = [("summary", "핵심 결론"), ("sec1", "1. 카탈로그"), ("sec2", "2. 선택 절차"),
       ("sec3", "3. 조합·원자"), ("sec4", "4. ATR% 일반화"), ("sec5", "5. 권고안"),
       ("sec6", "6. 한계")]

KEYS = [
    ("62개 조합 중 클린 두 구간에서 기준선을 이긴 것은 0개다",
     "적합 이전(2010–15)과 적합 이후(2023–26) 두 구간 모두에서 같은 side 기준선보다 나은 조합은 "
     "<b>62개 중 0개</b>. 2023년 이후 클린 구간에서는 62개 <b>전부</b>가 기준선보다 나쁘고 평균 −14.5%p다. "
     "원자 16개도 마찬가지로 0개다."),
    ("배포 중인 TKFIB는 클린 구간에서 기준선보다 11.2%p 나쁘다",
     "<code>combo_45_below</code>(전환선기준선+피보나치)의 2023–26 CAGR은 15.07%로, 필터를 걸지 않은 "
     "<code>baseline_below</code> 26.29%에 크게 못 미친다. 표본 1,797건으로 충분하다. "
     "카탈로그 순위도 C0 6위 → C2 <b>21위</b>로 내려앉는다."),
    ("선택 절차에는 기술이 있지만 대부분 top5 계열에서 나온다",
     "구간을 분리해 절차를 재실행하면 선택된 5개는 평가구간 백분위 64~79에 안착하고 무작위 5개보다 "
     "73~99.6% 확률로 낫다. 다만 폴드별 선택 내역을 보면 top5·기준선 픽은 평가구간 1~8위, "
     "<b>조합 픽은 14~37위</b>로 갈린다."),
    ("ATR% 우선 선택은 top5 계열의 성질이지 카탈로그 전체의 성질이 아니다",
     "75개 중 채택 기준을 통과한 것은 7개인데 그중 4개가 top5다(A1·S8·S17·S3, S13만 제외). "
     "방향 대조군이 결정적이다 — top5에서 ATR%<b>순</b>은 평균 +9.69%p인데 ATR%<b>역순</b>은 "
     "<b>−15.11%p</b>다. 조합 계열은 양방향 모두 ±1%p 이내로 잡음이다."),
    ("현행 '자연강도' 랭킹은 무작위 순서보다 겨우 나은 수준이다",
     "무작위 순서 20회를 잡음바닥으로 깔면, 현행 랭킹이 무작위 중앙값을 넘는 전략은 "
     "A구간 47/75, B구간 <b>39/75</b>에 그친다. 카탈로그 전반에서 자연강도는 사실상 동전던지기다."),
    ("통계 검증을 통과했던 4개 조합도 CAGR로는 살아남지 못한다",
     "OOS 부트스트랩 CI를 통과한 유일한 4개(전부 above)는 2023–26 uplift가 −3.7 ~ −8.9%p다. "
     "평균 <code>fwd_ret_60</code> 개선과 포트폴리오 CAGR은 다른 것을 재고 있었다."),
]


def dot_family(fam: str) -> str:
    cls = "breakout" if fam in ("top5", "baseline") else "channel"
    return f"<i class='dot {cls}'></i>"


def main() -> None:
    wf = pd.read_csv(R / "catalog78_walkforward_summary.csv", encoding="utf-8-sig")
    picks = pd.read_csv(R / "catalog78_walkforward_picks.csv", encoding="utf-8-sig")
    stab = pd.read_csv(R / "catalog78_rank_stability.csv", encoding="utf-8-sig")
    bywin = pd.read_csv(R / "catalog78_cagr_by_window.csv", encoding="utf-8-sig", index_col=0)
    combo = pd.read_csv(R / "catalog78_combo_uplift.csv", encoding="utf-8-sig")
    atoms = pd.read_csv(R / "catalog78_atom_attribution.csv", encoding="utf-8-sig")
    rank = pd.read_csv(R / "catalog78_ranking_rules.csv", encoding="utf-8-sig")
    pool = pd.read_parquet(R / "catalog78_pool.parquet", columns=["pool_id"])
    mem = pd.read_parquet(R / "catalog78_membership.parquet")

    valid = rank.dropna(subset=["ATR개선|A(10-17)", "ATR개선|B(18-26)"]).copy()
    for w in ("A(10-17)", "B(18-26)"):
        valid[f"역순개선|{w}"] = valid[f"ATR%역순|{w}"] - valid[f"현행(자연강도)|{w}"]

    H = [FONTS, "<style>", CSS, "</style>", "<div class='page'>"]
    H.append("<nav class='toc'>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t in TOC) + "</nav><main>")
    H.append(
        "<span class='eyebrow'>Strategy Catalog · Post-Selection Audit</span>"
        "<h1>78개 전략 카탈로그 사후평가</h1>"
        "<p class='dek'>배포 중인 Best5를 뽑아낸 카탈로그 전체를 되짚는다. 전략 각각이 아니라 "
        "<b>전략을 고른 절차</b>가 표본 밖에서 살아남는지가 이 문서의 질문이다.</p>")
    H.append(
        f"<div class='statbar'>"
        f"<div class='stat'><b>78</b><span>전략</span></div>"
        f"<div class='stat'><b>312</b><span>비교한 셀</span></div>"
        f"<div class='stat'><b>{len(mem):,}</b><span>후보 소속행</span></div>"
        f"<div class='stat'><b>{len(pool):,}</b><span>고유 후보</span></div>"
        f"<div class='stat'><b>0 / 62</b><span>클린 검증 통과 조합</span></div>"
        f"<div class='stat'><b>0 / 16</b><span>클린 검증 통과 원자</span></div></div>")

    H.append("<h2 id='summary'>핵심 결론</h2><div class='findings'>")
    for i, (t, b) in enumerate(KEYS, 1):
        H.append(f"<div class='key'><span class='n'>{i}</span><b>{t}</b>{b}</div>")
    H.append("</div>")

    # 1. 카탈로그
    H.append("<h2 id='sec1'>1. 무엇을 평가했나</h2>")
    H.append("<p>배포된 Best5는 <b>78개 전략 × 4개 조건(5종목·20% / 10종목·10% × FIFO / 자연강도) "
             "= 312개 셀에서 전체표본 최대 CAGR</b>로 뽑았다. 312번 비교해서 1등을 고르는 절차는 "
             "그 자체가 과적합원이다. 312셀의 CAGR은 평균 7.64% · 표준편차 4.68% · 최대 22.86%로, "
             "최댓값이 평균에서 3.25σ 떨어져 있다 — 312번 뽑기라면 우연히 나올 법한 자리다.</p>")
    fam = mem.groupby("family").agg(전략수=("strategy", "nunique"), 후보소속행=("pool_id", "size")).reset_index()
    fam["계열"] = fam.family.map({"baseline": "기준선", "combo": "피처 조합", "touch": "하단 접촉",
                                "top5": "Top5 단독", "channel_and": "채널 AND Top5"})
    H.append(tbl(fam[["계열", "전략수", "후보소속행"]]))
    H.append("<p class='mut'>피처 조합이 전략 수의 79%(62/78)를 차지하지만 후보 물량의 대부분은 "
             "Top5 단독(103.7만행)에서 나온다. 이 비대칭이 뒤에서 계속 나타난다.</p>")
    H.append("<div class='warn'><b>검증 엔진</b>: 이 문서의 모든 재생은 <code>fast_portfolio.py</code>로 "
             "돌렸고, 기존 <code>fair_strategy_ranking.py</code>가 만든 312행을 "
             "<b>최대 CAGR 차이 3.6e-15로 완전히 재현</b>한다"
             "(<code>results/catalog78_parity_check.csv</code>). 구간이 짧아 표본이 모자란 셀"
             "(후보 150건·체결 40건 미만)은 숫자를 내지 않고 제외했다.</div>")

    # 2. 선택 절차
    H.append("<h2 id='sec2'>2. 선택 절차 자체의 사후평가</h2>")
    H.append("<p>실제로 Best5를 만든 절차(312셀 → 전략별 최대 CAGR → 상위 5개)를 "
             "<b>선택구간과 평가구간을 분리해</b> 그대로 재실행했다. 선택은 앞구간만 보고 하고, "
             "성적은 뒷구간에서 잰다.</p>")
    H.append(tbl(wf))
    H.append("<p class='mut'>평가구간 백분위가 50이면 선택에 기술이 없다는 뜻이다. 실제로는 64~79로 "
             "<b>기술은 있다</b>. 무작위 5개 대비 우위 확률도 72.7~99.6%다. 다만 사후최적 5개"
             "(23.76~34.25%)와의 격차가 크고, 초기 폴드일수록 수축이 크다(8.00%p → 0.76%p).</p>")
    H.append("<h3>그런데 폴드별로 무엇이 뽑혔는지 보면 갈린다</h3>")
    pk = picks.copy()
    pk["계열"] = pk.family.map({"top5": "Top5", "baseline": "기준선", "combo": "조합"})
    pk = pk[["fold", "strategy", "계열", "select_cagr", "eval_cagr", "eval_rank_of_78"]]
    pk.columns = ["폴드", "전략", "계열", "선택구간 CAGR", "평가구간 CAGR", "평가구간 순위(78중)"]
    H.append(tbl(pk))
    top5_rank = picks[picks.family.isin(["top5", "baseline"])].eval_rank_of_78
    combo_rank = picks[picks.family == "combo"].eval_rank_of_78
    H.append(f"<div class='warn'><b>선택 절차의 기술은 사실상 Top5·기준선 계열에서만 나온다.</b> "
             f"뽑힌 Top5·기준선 픽 {len(top5_rank)}건의 평가구간 평균 순위는 "
             f"<b>{top5_rank.mean():.1f}위</b>인데, 조합 픽 {len(combo_rank)}건은 "
             f"<b>{combo_rank.mean():.1f}위</b>다(78개 중). 같은 절차인데 어떤 계열을 뽑았느냐가 "
             f"결과를 가른다.</div>")

    H.append("<h3>순위 안정성</h3>")
    H.append(tbl(stab))
    H.append("<h3>배포된 Best5의 구간별 카탈로그 순위 (78개 중)</h3>")
    deployed = ["top5_S8_solo", "baseline_below", "top5_S3_solo", "top5_S13_solo", "combo_45_below"]
    label = {"top5_S8_solo": "S8 변동성 돌파", "baseline_below": "RMSE×2 하단 기준선",
             "top5_S3_solo": "S3 Darvas Box", "top5_S13_solo": "S13 NR7",
             "combo_45_below": "TKFIB 전환선·기준선+피보나치"}
    ranks = bywin.rank(ascending=False)
    rr = ranks.loc[[s for s in deployed if s in ranks.index]].round(0).astype("Int64").reset_index()
    rr["전략"] = rr.strategy.map(label)
    H.append(tbl(rr[["전략"] + [c for c in ranks.columns]]))
    H.append("<div class='warn'>S8은 다섯 구간 전부 1~3위로 압도적으로 일관되고, 기준선·S3·S13도 "
             "제자리를 지킨다. <b>TKFIB만 클린 전방구간(C2)에서 21위로 내려앉는다.</b></div>")

    # 3. 조합·원자
    H.append("<h2 id='sec3'>3. 조합 62개와 원자 16개는 값을 하는가</h2>")
    H.append("<p>조합의 원자 임계값은 <code>analyze_feature_combinations.py</code>가 "
             "<b>2016–2022 train</b>에서 적합했는데, 카탈로그는 그 고정 임계값을 2010–2026 전체에 "
             "적용한다. 조합 표본의 49.8%가 그 적합구간 안에 있다. 그래서 세 구간으로 나눠 본다 — "
             "<b>C0 2010–15</b>(적합 이전, 클린) · <b>C1 2016–22</b>(적합구간, 참고만) · "
             "<b>C2 2023–26</b>(적합 이후, 유일한 전방 클린).</p>")
    H.append("<p>구간마다 길이와 국면이 달라 절대 CAGR은 비교가 안 되므로, 성과는 항상 "
             "<b>같은 구간·같은 조건으로 재생한 같은 side 기준선 대비 차이(uplift)</b>로 본다.</p>")
    summ = pd.DataFrame([
        ["C0(10-15) 클린(적합 이전)", int((combo["C0(10-15) uplift"] > 0).sum()),
         int(combo["C0(10-15) uplift"].notna().sum()), round(combo["C0(10-15) uplift"].mean(), 2)],
        ["C1(16-22) 적합구간(참고)", int((combo["C1(16-22) uplift"] > 0).sum()),
         int(combo["C1(16-22) uplift"].notna().sum()), round(combo["C1(16-22) uplift"].mean(), 2)],
        ["C2(23-26) 클린(적합 이후)", int((combo["C2(23-26) uplift"] > 0).sum()),
         int(combo["C2(23-26) uplift"].notna().sum()), round(combo["C2(23-26) uplift"].mean(), 2)],
    ], columns=["구간", "기준선을 이긴 조합", "평가 가능 조합", "평균 uplift %p"])
    H.append(tbl(summ))
    H.append("<div class='warn'><b>2023년 이후 클린 구간에서 기준선을 이긴 조합은 62개 중 0개다.</b> "
             "평균 −14.5%p. C0와 C2 두 클린 구간 모두에서 이긴 조합도 0개다. "
             "구조는 단순하다 — 이미 강한 하단 기준선에 조건을 더 걸면 표본만 줄고, 슬롯 수가 고정된 "
             "포트폴리오에서는 그게 곧 체결 품질 저하와 자본 유휴로 이어진다.</div>")
    H.append("<h3>OOS 부트스트랩을 통과했던 4개 조합</h3>")
    show = ["strategy", "combination", "C0(10-15) uplift", "C1(16-22) uplift", "C2(23-26) uplift"]
    ok = combo[combo.oos_robust][show].copy()
    ok.columns = ["전략", "조합", "C0 uplift", "C1 uplift", "C2 uplift"]
    H.append(tbl(ok))
    H.append("<p class='mut'>이 넷은 평균 <code>fwd_ret_60</code> 개선폭의 신뢰구간이 0을 넘었던 "
             "유일한 조합들이다. 그런데 포트폴리오 CAGR로 재보면 C2에서 −3.7 ~ −8.9%p다. "
             "두 지표가 다른 것을 재고 있었다는 뜻이고, 매매 판단의 기준은 후자여야 한다.</p>")
    H.append("<h3>배포 중인 TKFIB</h3>")
    tk = combo[combo.strategy == "combo_45_below"]
    tkshow = tk[["C0(10-15) CAGR", "C1(16-22) CAGR", "C2(23-26) CAGR",
                 "C0(10-15) uplift", "C1(16-22) uplift", "C2(23-26) uplift", "C2(23-26) n"]].copy()
    tkshow.columns = ["C0 CAGR", "C1 CAGR", "C2 CAGR", "C0 uplift", "C1 uplift", "C2 uplift", "C2 표본"]
    H.append(tbl(tkshow))
    H.append("<h3>원자 16개의 직접 기여</h3>")
    H.append("<p>조합 안이 아니라 기준선에 원자를 하나씩만 걸어 재생했다. 여집합(원자를 만족하지 "
             "<b>않는</b> 후보만)도 같이 본다 — 여집합이 똑같이 좋으면 그 원자는 일을 안 하는 것이다.</p>")
    ac = ["side", "atom", "적중률%", "C0(10-15) uplift", "C1(16-22) uplift", "C2(23-26) uplift"]
    at = atoms[ac].copy()
    at.columns = ["side", "원자", "적중률%", "C0 uplift", "C1 uplift", "C2 uplift"]
    H.append(tbl(at))
    H.append("<p class='mut'>16개 전부가 C2에서 음수다. C0에서 가장 좋았던 below 전환선기준선"
             "(+3.96%p)·수평SR(+3.53%p)조차 C2에서는 −7.19%p·−11.75%p로 뒤집힌다.</p>")

    # 4. ATR
    H.append("<h2 id='sec4'>4. ATR% 우선 선택은 어디까지 일반화되나</h2>")
    H.append("<p>직전 사후평가에서 S8·S3는 같은 날 후보를 ATR% 내림차순으로 고르면 크게 개선됐다. "
             "그게 개별 전략의 우연인지 구조적 성질인지를 카탈로그 전체에서 확인했다. "
             "판정 기준은 실행 전에 고정했다 — <b>A·B 두 구간 모두에서 현행보다 낫고, 그 개선폭이 "
             "무작위 순서 20회 분포의 90분위를 넘을 것.</b></p>")
    famtab = valid.groupby("family").agg(
        전략수=("strategy", "size"),
        두구간개선=("ATR 두구간 개선", "sum"),
        채택=("ATR 채택", "sum"),
        정방향_B평균=("ATR개선|B(18-26)", "mean"),
        역방향_B평균=("역순개선|B(18-26)", "mean")).round(2).reset_index()
    famtab.columns = ["계열", "전략수", "두 구간 개선", "채택", "ATR%순 B평균 %p", "ATR%역순 B평균 %p"]
    H.append(tbl(famtab))
    H.append("<div class='warn'><b>방향 대조군이 결론을 가른다.</b> Top5 계열에서 ATR%<b>순</b>은 "
             "평균 +9.69%p인데 ATR%<b>역순</b>은 −15.11%p다 — 순서를 뒤집으면 크게 나빠지는, "
             "진짜 신호의 모습이다. 반면 조합 계열은 정방향 +0.17%p / 역방향 −0.75%p로 "
             "양쪽 다 잡음 크기다. <b>ATR% 규칙은 돌파 계열의 성질이지 카탈로그 전체의 성질이 아니다.</b></div>")
    t5 = valid[valid.family == "top5"][["strategy", "ATR개선|A(10-17)", "ATR개선|B(18-26)",
                                        "역순개선|A(10-17)", "역순개선|B(18-26)"]].round(2)
    t5.columns = ["전략", "ATR%순 A", "ATR%순 B", "역순 A", "역순 B"]
    H.append("<h3>Top5 5개 상세</h3>")
    H.append(tbl(t5))
    H.append("<p class='mut'>S13만 정방향 개선이 +0.34%p로 사실상 없다. 직전 분석에서 S13을 "
             "현행 유지로 남긴 판단이 카탈로그 수준에서도 재확인된다.</p>")
    a_better = int((valid["현행(자연강도)|A(10-17)"] > valid["무작위중앙|A(10-17)"]).sum())
    b_better = int((valid["현행(자연강도)|B(18-26)"] > valid["무작위중앙|B(18-26)"]).sum())
    H.append(f"<div class='warn'><b>덤으로 나온 결과 — 현행 자연강도 랭킹은 무작위와 큰 차이가 없다.</b> "
             f"무작위 순서 20회의 중앙값을 넘는 전략이 A구간 {a_better}/{len(valid)}, "
             f"B구간 <b>{b_better}/{len(valid)}</b>에 그친다. 카탈로그 전반에서 자연강도 점수는 "
             f"사실상 동전던지기이고, Best5가 그 랭킹으로 좋은 성과를 낸 것은 "
             f"랭킹이 좋아서가 아니라 <b>전략 자체가 좋아서</b>일 가능성이 크다.</div>")

    # 5. 권고안
    H.append("<h2 id='sec5'>5. 권고안</h2>")
    H.append("<ul>"
             "<li><b>TKFIB(<code>combo_45_below</code>)를 배포 목록에서 내리는 것을 검토한다.</b> "
             "클린 전방구간에서 기준선 대비 −11.21%p이고 카탈로그 순위도 21위다. "
             "이 전략은 <code>baseline_below</code>(=배포 중인 RMSE2)의 부분집합이므로, "
             "필터를 떼면 곧 RMSE2가 된다. 슬롯을 RMSE2에 합치거나 Top5 계열로 돌리는 편이 낫다. "
             "<b>다만 이건 실계좌 구성 변경이라 사용자 승인 없이는 진행하지 않는다.</b></li>"
             "<li><b>피처 조합 62개 계열 전체를 연구 산출물로 강등한다.</b> 클린 구간 통과 0/62, "
             "원자 0/16이다. 새 전략을 이 카탈로그에서 더 찾는 것은 기대값이 낮다.</li>"
             "<li><b>ATR% 랭킹은 Top5(돌파) 계열에만 적용한다.</b> 이미 S8·S3에 반영했고, "
             "A1·S17도 같은 성질을 보인다(각각 +6.76%p·+9.08%p). 채널·조합 계열에는 적용하지 않는다.</li>"
             "<li><b>앞으로 전략을 고를 때는 전체표본 최대 CAGR을 쓰지 않는다.</b> 2절의 절차를 "
             "표준으로 삼는다 — 앞구간에서 고르고 뒷구간에서 재고, 무작위 5개 분포와 대조한다.</li>"
             "</ul>")

    # 6. 한계
    H.append("<h2 id='sec6'>6. 이 분석의 한계</h2>")
    H.append("<ul>"
             "<li><b>생존편향</b>: 종목 유니버스가 <b>현재</b> S&amp;P500 구성종목이라 모든 절대 CAGR이 "
             "위로 편향돼 있다. 78개가 같은 유니버스를 공유하므로 전략 간 상대비교는 유효하다.</li>"
             "<li><b>비용 미반영</b>: 수수료·슬리피지·세금이 전부 0이다.</li>"
             "<li><b>Top5 계열의 출처</b>: A1·S8·S13·S17·S3는 별도 프로젝트에서 이미 상위 5개로 "
             "선별돼 넘어온 것이고 손익비도 전략마다 손으로 정해져 있다(RR 2.0~4.0). "
             "그 선별 과정은 이 저장소에서 감사할 수 없다. 조합 계열보다 <b>덜</b> 오염된 게 아니라 "
             "<b>오염 여부를 알 수 없는</b> 쪽에 가깝다.</li>"
             "<li><b>C0는 전방 검증이 아니다</b>: 2010–15는 원자 적합 이전이라 깨끗하지만 과거 방향의 "
             "검증이다. 전방 클린 구간은 2023–26 하나뿐이고 3.6년으로 짧다.</li>"
             "<li><b>구간 경계</b>: 구간은 진입일 기준으로 자르고 청산은 실제 날짜까지 간다. "
             "구간 말에 진입한 거래의 손익이 다음 구간으로 새는 것을 허용한 것이다.</li>"
             "</ul>")
    H.append("<footer>생성 스크립트 <code>build_catalog_analysis_report.py</code> · 분석 "
             "<code>build_catalog_candidates.py</code>, <code>evaluate_catalog_selection.py</code>, "
             "<code>evaluate_catalog_attribution.py</code>, <code>evaluate_catalog_ranking.py</code> · "
             "엔진 <code>fast_portfolio.py</code>(패리티 312/312)</footer>")
    H.append("</main></div>")

    html = ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>78개 전략 카탈로그 사후평가</title></head><body>" + "".join(H) + "</body></html>")
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
