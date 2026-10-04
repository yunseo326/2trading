"""Best5 매매일지 사후분석 리포트 생성."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from report_design import CSS, FONTS, dot, esc, tbl

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"
OUT = ROOT / "reports" / "best5-journal-analysis.html"
NAME = {"top5_S8_solo": "S8", "baseline_below": "RMSE2", "top5_S3_solo": "S3",
        "top5_S13_solo": "S13", "combo_45_below": "TKFIB"}
LABEL = {"S8": "S8 변동성 돌파", "S3": "S3 Darvas Box", "S13": "S13 NR7",
         "RMSE2": "RMSE×2 하단 기준선", "TKFIB": "전환선·기준선+피보나치"}
FAMILY = {"S8": "돌파", "S3": "돌파", "S13": "돌파", "RMSE2": "채널", "TKFIB": "채널"}
PNL = "누적손익$"


def journal() -> pd.DataFrame:
    d = pd.read_parquet(R / "best5_journal_enriched.parquet")
    d["strat"] = d.strategy.map(NAME)
    d["grp"] = np.where(d.strat.isin(["RMSE2", "TKFIB"]), "채널복귀", "돌파추세")
    return d


def strategy_table(d: pd.DataFrame) -> str:
    rows = []
    order = (d.groupby("strat").pnl.sum().sort_values(ascending=False)).index
    for s in order:
        g = d[d.strat == s]
        w = g.return_pct > 0
        gains, losses = g.return_pct[w], g.return_pct[~w]
        hold = max(g.hold_days.median(), 1)
        pf = gains.sum() / abs(losses.sum())
        cells = [
            f"<td class='labelcell'>{dot(FAMILY[s])}{esc(LABEL[s])}</td>",
            f"<td class='num'>{len(g):,}</td>",
            f"<td class='num'>{100*w.mean():.1f}%</td>",
            f"<td class='num {'pos' if g.return_pct.mean()>0 else 'neg'}'>{g.return_pct.mean():+.2f}%</td>",
            f"<td class='num pos'>{gains.mean():+.2f}%</td>",
            f"<td class='num neg'>{losses.mean():+.2f}%</td>",
            f"<td class='num'>{pf:.2f}</td>",
            f"<td class='num'>{int(hold)}일</td>",
            f"<td class='num'>{365/hold:.1f}회/년</td>",
            f"<td class='num pos'>${g.pnl.sum():,.0f}</td>",
        ]
        rows.append("<tr>" + "".join(cells) + "</tr>")
    head = ("<tr><th>전략</th><th>거래수</th><th>승률</th><th>평균수익</th><th>평균이익</th>"
            "<th>평균손실</th><th>손익비</th><th>보유중앙값</th><th>연환산회전</th><th>누적손익</th></tr>")
    return f"<div class='scroll'><table><thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div>"


def exit_table(d: pd.DataFrame) -> pd.DataFrame:
    t = (d.groupby(["grp", "exit_reason"])
           .agg(거래수=("return_pct", "size"), 평균수익=("return_pct", "mean"),
                승률=("win", "mean"), 보유중앙값=("hold_days", "median")).reset_index())
    t["비중%"] = (100 * t.거래수 / t.groupby("grp").거래수.transform("sum")).round(1)
    t["평균수익"] = t.평균수익.round(2)
    t["승률"] = (100 * t.승률).round(1)
    t["보유중앙값"] = t.보유중앙값.astype(int)
    t = t[["grp", "exit_reason", "거래수", "비중%", "평균수익", "승률", "보유중앙값"]]
    return t.rename(columns={"grp": "전략군", "exit_reason": "청산사유", "평균수익": "평균수익%",
                             "승률": "승률%", "보유중앙값": "보유중앙값(일)"})


def ticker_tables(d: pd.DataFrame):
    t = (d.groupby("ticker").agg(종목명=("name", "first"), 섹터=("sector", "first"),
                                 거래수=("return_pct", "size"), 전략수=("strat", "nunique"),
                                 승률=("win", "mean"), 평균수익=("return_pct", "mean"),
                                 누적손익=("pnl", "sum"), 평균ATR=("atr_pct", "mean")).reset_index())
    t["승률"] = (100 * t.승률).round(1)
    t["평균수익"] = t.평균수익.round(2)
    t["누적손익"] = t.누적손익.round(0).astype(int)
    t["평균ATR"] = t.평균ATR.round(2)
    t = t.rename(columns={"ticker": "티커", "승률": "승률%", "평균수익": "평균수익%",
                          "누적손익": PNL, "평균ATR": "평균ATR%"})
    order = t.sort_values(PNL, ascending=False)
    return order.head(25), order.tail(15).iloc[::-1], order


def persistence(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for g, sub in d.groupby("grp"):
        a = sub[sub.year <= 2017].groupby("ticker").return_pct.agg(["mean", "size"])
        b = sub[sub.year >= 2018].groupby("ticker").return_pct.agg(["mean", "size"])
        m = a.join(b, lsuffix="_a", rsuffix="_b").query("size_a>=5 and size_b>=5")
        q = m.mean_a.quantile([.25, .75])
        rows.append({"전략군": g, "검정 티커수": len(m),
                     "상관(피어슨)": round(m.mean_a.corr(m.mean_b), 3),
                     "상관(스피어만)": round(m.mean_a.corr(m.mean_b, method="spearman"), 3),
                     "전반기 상위25%→후반기%": round(m[m.mean_a >= q[.75]].mean_b.mean(), 2),
                     "전반기 하위25%→후반기%": round(m[m.mean_a <= q[.25]].mean_b.mean(), 2),
                     "후반기 전체 평균%": round(m.mean_b.mean(), 2)})
    return pd.DataFrame(rows)


def feature_table(a: pd.DataFrame) -> pd.DataFrame:
    a = a.copy()
    a["half"] = np.where(a.entry_date <= "2017-12-31", "A", "B")
    feats = [("atr_pct", "ATR%(변동성)"), ("selection_score", "신호강도"),
             ("dist_to_resistance_pct", "저항까지 여유"), ("dist_52w_high_pct", "52주 고점과의 거리"),
             ("close", "주가 수준"), ("rsi_14", "RSI14"), ("breadth_ma200", "시장폭(MA200 상회%)"),
             ("ret_60d", "직전 60일 수익률"), ("vs_ma50_pct", "MA50 대비 위치")]
    rows = []
    for code, sub in a.groupby("code"):
        for col, ko in feats:
            x = sub.dropna(subset=[col]).copy()
            x["q"] = x.groupby("half")[col].transform(
                lambda s: pd.qcut(s, 5, labels=False, duplicates="drop"))
            t = x.pivot_table(index="q", columns="half", values="return_pct", aggfunc="mean")
            if t.shape != (5, 2):
                continue
            sa, sb = t.A.iloc[-1] - t.A.iloc[0], t.B.iloc[-1] - t.B.iloc[0]
            rows.append({"전략": code, "지표": ko,
                         "A기간(10-17) Q1→Q5 평균수익%": " → ".join(f"{v:.2f}" for v in t.A),
                         "A 스프레드": round(sa, 2),
                         "B기간(18-26) Q1→Q5 평균수익%": " → ".join(f"{v:.2f}" for v in t.B),
                         "B 스프레드": round(sb, 2), "부호일치": "O" if sa * sb > 0 else "X"})
    f = pd.DataFrame(rows)
    f["전략"] = pd.Categorical(f.전략, ["S8", "S3", "S13", "RMSE2", "TKFIB"])
    return f.sort_values(["전략", "지표"])


def pivot(df: pd.DataFrame, code: str) -> pd.DataFrame:
    cols = ["P1(10-15)", "P2(16-20)", "P3(21-26)", "전체"]
    if "period" in df.columns:
        sub = df[df.code == code]
        t = sub.pivot(index="variant", columns="period", values="CAGR")[cols].round(2)
        t["MDD전체"] = sub.pivot(index="variant", columns="period", values="MDD")["전체"].round(1)
        t["체결수"] = sub.pivot(index="variant", columns="period", values="n")["전체"].astype(int)
    else:
        t = df[df.code == code].set_index("variant")[cols + ["MDD전체", "체결"]]
        t = t.rename(columns={"체결": "체결수"})
    t = t.reset_index().rename(columns={"variant": "선택규칙", "전체": "전체 CAGR%"})
    return t.sort_values("전체 CAGR%", ascending=False)


TOC = [
    ("summary", "핵심 결론"), ("sec1", "1. 전체 성적"), ("sec2", "2. 성공 종목"),
    ("sec3", "3. 상태 변수"), ("sec4", "4. 개선 실험"), ("sec5", "5. 권고안"),
    ("sec6", "6. 손절 실험"),
    ("sec7", "7. ATR 무작위 추출"), ("sec8", "8. 정정"),
]

KEYS = [
    ("성공 '종목'은 재현되지 않는다",
     "전반기 성적 상위 25% 티커의 후반기 성적은 돌파군 6.21%, 하위 25%는 3.27%(전체 4.77%)로 차이가 작고, "
     "채널군은 1.13% vs 0.79%로 사실상 없다. 티커 화이트리스트는 근거가 약하다."),
    ("재현되는 것은 종목이 아니라 진입시점 변동성(ATR%)이다",
     "5개 전략 전부, 학습·검증 두 구간 전부에서 ATR% 상위 후보의 수익률이 하위보다 높았다. "
     "S8은 검증구간에서 Q1 0.37% vs Q5 5.16%다."),
    ("S8의 같은 날 후보 정렬을 자연강도에서 ATR%로 바꾸면 CAGR 22.05% → 41.11%",
     "3개 하위기간 전부 개선(12.66→19.44 / 25.85→43.69 / 23.77→45.82), 슬롯 5·10·15·20 전부 개선, "
     "상위 수익 10건을 빼도 평균 4.73% vs 현행 2.14%."),
    ("S3도 같은 방향으로 개선되지만 S13은 개선되지 않는다",
     "S3 CAGR 20.43% → 24.55%, MDD −31.2% → −29.1%, 슬롯 4종류 전부 개선. "
     "S13은 P1에서 13.06% → 8.08%로 나빠져 현행 유지를 권한다."),
    ("채널전략의 진짜 구멍은 강제청산 5.1%, 평균 −11.3%",
     "RMSE2·TKFIB 수익은 6일 만에 되돌린 소액 거래의 누적이고, 되돌리지 않은 채 85일 강제청산된 144건이 그 상당 부분을 깎는다. "
     "현재 채널 전략에는 손절 규칙 자체가 없다."),
    ("검증에서 탈락한 아이디어도 함께 기록한다",
     "시장폭 필터, MA200 레짐 필터, 전략 간 교차확인은 모두 무효였다. "
     "특히 교차확인은 ±7일 창을 쓰면 대폭 개선처럼 보이지만 미래 신호를 참조한 룩어헤드였다."),
    ("채널 전략에 고정 ATR 손절을 붙여봤지만 전부 역효과였다",
     "1~8배 ATR 손절 9종을 실측한 결과 모든 배수에서 MDD가 현행(−22.7%)보다 악화됐다(−25.2%~−50.9%). "
     "2020년 3월 같은 급락장에서 되돌아왔을 거래를 손절이 먼저 잘라 회전율만 키운다(6절)."),
    ("ATR 거래는 한 종목보다 반복·분산에서 기대값이 드러난다",
     "S8·S3 ATR 채택 거래 2,149건을 연도·티커 구분 없이 섞으면 단일 거래 중앙값은 −0.11%지만 평균은 +5.45%다. "
     "50건 동일비중 무작위 바스켓은 100,000회 중 95.18%가 플러스였다(7절).")
]


def main() -> None:
    d = journal()
    cand = pd.read_parquet(R / "best5_candidates_enriched.parquet")
    st_html = strategy_table(d)
    ex = exit_table(d)
    top, bot, allt = ticker_tables(d)
    pers = persistence(d)
    feat = feature_table(cand)
    sub = pd.read_csv(R / "best5_ranking_subperiods.csv", encoding="utf-8-sig")
    reg = pd.read_csv(R / "best5_regime_variants.csv", encoding="utf-8-sig")
    cc = pd.read_csv(R / "best5_crossconfirm_backward_variants.csv", encoding="utf-8-sig")

    tot = d.pnl.sum()
    top10 = allt.head(10)[PNL].sum()
    top25 = top[PNL].sum()
    losers = int((allt[PNL] < 0).sum())

    nav = "".join(f"<a href='#{i}'>{t}</a>" for i, t in TOC)

    H = [f"{FONTS}<style>{CSS}</style><div class='page'><nav class='toc'>{nav}</nav><main>"]

    H.append(
        "<span class='eyebrow'>Best5 Trading Desk · Post-Trade Research</span>"
        "<h1>매매일지 사후분석 — 성공 종목과 선택규칙 개선</h1>"
        "<p class='dek'>best5-daily-dashboard가 쓰는 5개 전략의 실제 체결 매매일지와 "
        "선택편향 없는 후보 신호 전수를 함께 재검증했다.</p>")
    H.append(
        f"<div class='statbar'>"
        f"<div class='stat'><b>{len(d):,}</b><span>실제 체결(건)</span></div>"
        f"<div class='stat'><b>{len(cand):,}</b><span>후보 신호(건)</span></div>"
        f"<div class='stat'><b>{d.ticker.nunique()}</b><span>거래 종목수</span></div>"
        f"<div class='stat'><b>{100*d.win.mean():.1f}%</b><span>전체 승률</span></div>"
        f"<div class='stat'><b>${tot/1e6:.2f}M</b><span>누적손익(5계좌 합)</span></div>"
        f"<div class='stat'><b>10-01→26-08</b><span>표본 기간</span></div></div>")
    H.append("<p class='mut'>모든 개선안은 학습구간(2010–2017)에서 발굴하고 검증구간(2018–2026) 및 "
             "3개 하위기간(P1 2010–15 · P2 2016–20 · P3 2021–26)에서 재현되는지 확인했다.</p>")

    H.append("<h2 id='summary'>핵심 결론</h2>")
    H.append("<div class='findings'>")
    for i, (t, b) in enumerate(KEYS, 1):
        H.append(f"<div class='key'><span class='n'>{i}</span><b>{t}</b>{b}</div>")
    H.append("</div>")

    H.append("<h2 id='sec1'>1. 매매일지 전체 성적</h2>")
    H.append("<p>각 전략을 10만 달러 독립 계좌로 재생한 실제 수락 거래 기준이다. "
             "채널 두 전략은 5종목·20%, 돌파 세 전략은 10종목·10% 배분이다.</p>")
    H.append(f"<div class='legend'><span>{dot('돌파')}돌파추세 (S8·S3·S13)</span>"
             f"<span>{dot('채널')}채널복귀 (RMSE2·TKFIB)</span></div>")
    H.append(st_html)
    H.append(f"<p class='mut'>전체 {len(d):,}건, 승률 {100 * d.win.mean():.1f}%, "
             f"평균 {d.return_pct.mean():.2f}%, 누적손익 ${tot:,.0f}. 승률 76%의 채널 전략은 건당 1%를 6일에 벌고, "
             f"승률 39~57%의 돌파 전략은 건당 2~4.5%를 28~84일에 번다. 서로 성격이 완전히 다르므로 이후 분석도 두 군으로 나눠서 본다.</p>")
    H.append("<h3>청산사유 해부</h3>")
    H.append(tbl(ex))
    H.append("<div class='warn'>채널복귀 전략의 <code>horizon_forced</code> 144건(5.1%)은 평균 −11.3%다. "
             "나머지 2,783건이 평균 +1.70%를 버는 구조라 이 5%가 수익의 큰 몫을 되돌린다. "
             "채널 전략에는 손절 규칙이 없고, 되돌림이 오지 않으면 85일을 그대로 버틴다.</div>")

    H.append("<h2 id='sec2'>2. 성공 종목 — 관측치와 재현성</h2>")
    H.append(f"<p>누적손익 상위 25종목이 전체 손익의 <b>{100 * top25 / tot:.1f}%</b>, "
             f"상위 10종목이 <b>{100 * top10 / tot:.1f}%</b>를 만들었다. "
             f"반대로 {d.ticker.nunique()}종목 중 <b>{losers}종목</b>은 누적 손실이다.</p>")
    H.append("<h3>누적손익 상위 25종목</h3>")
    H.append(tbl(top))
    H.append("<h3>누적손익 하위 15종목</h3>")
    H.append(tbl(bot))
    H.append("<h3>그런데 이 목록은 미래에 재현되지 않는다</h3>")
    H.append("<p>전반기(2010–2017)와 후반기(2018–2026)에 각각 5건 이상 거래된 티커만 놓고 "
             "전반기 성적이 후반기 성적을 예측하는지 검정했다.</p>")
    H.append(tbl(pers))
    H.append("<div class='warn'>돌파군은 스피어만 0.247의 약한 지속성이 있고 채널군은 −0.048로 지속성이 없다. "
             "게다가 상위 종목 대부분(CVNA·PLTR·SMCI·VRT·RDDT·APP)은 <b>거래 당시 급등 국면이던 종목</b>이지 "
             "미리 알 수 있던 종목이 아니다. 따라서 성공 종목 리스트로 필터링하는 대신, "
             "그 종목들이 <b>신호 시점에 공유했던 상태</b>를 조건으로 삼아야 한다.</div>")
    H.append(f"<p>상위 25종목의 신호시점 평균 ATR%는 {top['평균ATR%'].mean():.2f}%, "
             f"하위 15종목은 {bot['평균ATR%'].mean():.2f}%다. 이 차이가 다음 절의 출발점이다.</p>")

    H.append("<h2 id='sec3'>3. 재현되는 상태 변수</h2>")
    H.append(f"<p>수락된 거래가 아니라 <b>후보 신호 {len(cand):,}건 전수</b>를 학습구간 A와 검증구간 B로 나눠 "
             "각 지표 5분위별 평균 수익률을 비교했다. 선택편향이 없고 두 구간에서 부호가 같아야 실전에 쓸 수 있다.</p>")
    H.append(tbl(feat))
    H.append("<p class='mut'>ATR%는 5개 전략 전부에서 두 구간 모두 단조 우상향이고 스프레드도 가장 크다. "
             "신호강도와 저항까지 여유도 전부 일치한다. 시장폭·직전수익률·MA50 대비 위치는 방향은 일치하지만"
             "(약세일수록 유리) 뒤에서 보듯 실제 CAGR로 연결되지 않는다.</p>")
    H.append("<p><b>메커니즘</b>: ATR%가 높으면 이익과 손실의 분산이 함께 커진다. 실제로 돌파군 상위 10% 거래의 "
             "진입시 ATR%는 4.65, 하위 10%는 4.73으로 거의 같다. 그런데 이 전략들은 손실을 손절로 자르고 이익은 "
             "목표·기간까지 끌고 가는 <b>비대칭 손익구조</b>라 분산 확대가 기대값 확대로 이어진다. "
             "즉 ATR% 우선 선택은 이기는 종목을 고르는 규칙이 아니라 <b>전략의 비대칭성을 더 크게 쓰는 규칙</b>이다.</p>")

    H.append("<h2 id='sec4'>4. 개선 실험 결과</h2>")
    H.append("<p>후보 신호와 청산규칙은 그대로 두고 <b>같은 날 슬롯을 누구에게 줄 것인가</b>만 바꿔 "
             "전체 포트폴리오를 재생했다. S8은 하루 평균 100건의 후보가 나오는데 슬롯은 10개뿐이라 "
             "사실상 선택규칙이 성과의 전부다.</p>")
    counts = cand.code.value_counts()
    for code, table in (("S8", sub), ("S3", sub), ("S13", sub), ("RMSE2", reg), ("TKFIB", reg)):
        H.append(f"<h3>{dot(FAMILY[code])}{LABEL[code]} — 후보 {counts[code]:,}건</h3>")
        H.append(tbl(pivot(table, code)))
    H.append("<p class='mut'>현행은 지금 대시보드가 쓰는 규칙이다(돌파군 = 자연강도 내림차순, "
             "채널군 = FIFO 티커 알파벳순). P1·P2·P3 세 구간 모두에서 현행을 이겨야 채택 후보로 봤다.</p>")

    H.append("<h3 style='margin-top:34px'>탈락한 아이디어</h3>")
    H.append("<ul>"
             "<li><b>시장폭 필터</b> — 후보 단위로는 시장폭이 낮을 때 수익률이 확실히 높다"
             "(S8 검증구간 Q1 3.66% vs Q5 1.19%). 그런데 시장폭이 높은 날 매수를 건너뛰면 자본이 놀아서 "
             "CAGR이 오히려 떨어진다. 기대값과 복리는 다른 문제다.</li>"
             "<li><b>MA200 레짐 필터</b> — 상회만/하회만 어느 쪽도 3구간 일관성이 없다.</li>"
             "<li><b>전략 간 교차확인</b> — ±7일 창에서는 RMSE2 CAGR 21.61% → 34.71%로 극적으로 좋아 보였지만 "
             "<b>미래 7일 신호를 참조한 룩어헤드</b>였다. 과거 7일만 보도록 고치자 효과가 사라졌고, "
             "교차확인이 0건인 후보가 오히려 더 좋았다.</li></ul>")
    H.append(tbl(cc[["code", "variant", "P1(10-15)", "P2(16-20)", "P3(21-26)", "전체", "MDD전체", "체결"]]
                 .rename(columns={"code": "전략", "variant": "선택규칙", "전체": "전체 CAGR%", "체결": "체결수"})))

    H.append("<h2 id='sec5'>5. 권고안</h2>")
    H.append("<ul>"
             "<li><b>S8 · S3 — 같은 날 후보 정렬을 자연강도에서 ATR% 내림차순으로 바꾼다.</b> "
             "S8 CAGR 22.05% → 41.11%(MDD −29.8% → −35.9%), S3 20.43% → 24.55%(MDD −31.2% → −29.1%). "
             "S8은 MDD가 6%p 커지므로 슬롯 10개 유지가 전제다(슬롯 5개면 MDD −46.9%).</li>"
             "<li><b>S13 — 현행 유지.</b> ATR% 정렬이 P1에서 13.06% → 8.08%로 나빠져 채택 근거가 없다.</li>"
             "<li><b>RMSE2 — FIFO 대신 신호강도 정렬 + 거래량 급증 상위 10% 제외.</b> "
             "CAGR 21.61% → <b>22.84%</b>, MDD −25.9% → −25.6%. "
             "P1 17.23→18.52, P2 22.95→24.79 개선, P3 24.87→24.72 동등. "
             "거래량 급증 구간이 강제청산 발생률이 가장 높은 구간(10.9%)이라는 점과도 맞는다.</li>"
             "<li><b>TKFIB — 신호강도와 저항여유를 절반씩.</b> CAGR은 16.99% → 17.21%로 큰 차이가 없지만 "
             "하위기간 편차가 17.9/23.2/10.9 → 17.3/17.9/17.8로 안정된다.</li>"
             "<li><b>채널 전략에는 손절을 붙이지 않는다 — 6절에서 실측했다.</b> "
             "고정 ATR 손절은 CAGR·MDD 어느 쪽으로 봐도 현행(무손절)을 이기지 못했다.</li>"
             "</ul>")
    H.append("<div class='warn'>이 리포트의 모든 수치는 수수료·슬리피지·세금을 반영하지 않은 연구용 백테스트다. "
             "특히 6일 보유 채널 전략은 연 60회 회전이라 실거래 비용에 민감하다. "
             "ATR% 우선 선택이 고르는 종목의 20일 평균 거래대금 중앙값은 2.51억 달러로 현행(1.85억 달러)보다 오히려 크지만, "
             "주가 중앙값은 $52 → $38로 낮아진다.</div>")
    stop = pd.read_csv(R / "best5_channel_stoploss_sweep.csv", encoding="utf-8-sig")
    H.append("<h2 id='sec6'>6. 채널 전략 손절 실험</h2>")
    H.append("<p>4·5절 권고안은 선택규칙만 바꿨을 뿐 청산규칙은 그대로 뒀다. 채널복귀 전략의 진짜 손실원인이 "
             "강제청산 144건(평균 −11.3%)이었으므로, RMSE×2 하단 이벤트에 <b>신호 시점 ATR의 배수만큼 고정 손절</b>을 "
             "추가했을 때 실제로 나아지는지 확인했다. 후보는 2010–2026-08 하단 이탈 신호 16,036~16,099건, "
             "포트폴리오는 새로 채택한 RMSE2 규칙(강도순 + 거래량급증 상위10% 제외, 5종목·20%)으로 재생했다.</p>")
    H.append(tbl(stop))
    H.append("<div class='warn'><b>결론: 손절을 넣지 않는다.</b> ATR 1~8배 아홉 종류 전부에서 MDD가 현행 "
             "(무손절, −22.7%)보다 악화됐다(−25.2%~−50.9%). CAGR도 4배(30.35%)를 빼면 대부분 현행(29.44%)에 못 미친다. "
             "원인은 2020년 3월 같은 급락 구간을 들여다보면 드러난다 — 같은 기간 진입 835건 중 현행은 되돌림 788건· "
             "강제청산 47건으로 평균 −1.28%에 그치지만, 2.5배 손절을 넣으면 그중 363건이 되돌아오기 전에 손절부터 "
             "맞아 평균 −2.88%로 더 나빠진다. 손절이 회전율만 높여(연간 채택 829건 → 1,373건) 상관관계 높은 급락 구간 "
             "노출을 오히려 늘린다. 채널복귀 전략의 전제 자체가 '곧 되돌아온다'는 것이라, 그 되돌림을 기다리지 못하고 "
             "먼저 잘라내는 규칙은 구조적으로 맞지 않는다.</div>")

    H.append("<h2 id='sec7'>7. ATR 채택 거래 무작위 추출 분포</h2>")
    H.append("<p>연도별 성과나 특정 종목의 영향에서 벗어나 ATR 선택규칙 자체의 분포를 보기 위해, "
             "ATR% 우선순위로 실제 채택된 <b>S8 1,273건·S3 876건, 총 2,149건</b>을 연도와 티커 구분 없이 "
             "하나의 모집단으로 섞었다. 복원추출 100,000회로 단일 거래와 5·10·20·50개 동일비중 바스켓의 "
             "평균 거래수익률을 측정했다.</p>")
    atr_pool = pd.DataFrame([
        ["S8", "1,273", "5.72%", "−1.46%", "45.64%", "−19.11%", "+55.58%"],
        ["S3", "876", "5.06%", "+2.27%", "55.94%", "−21.87%", "+48.43%"],
        ["S8+S3", "2,149", "5.45%", "−0.11%", "49.84%", "−20.54%", "+54.33%"],
    ], columns=["거래 풀", "거래수", "평균수익", "중앙값", "승률", "하위 5%", "상위 5%"])
    H.append("<h3>단일 ATR 거래의 경험분포</h3>")
    H.append(tbl(atr_pool))
    H.append("<div class='warn'><b>평균 +5.45%와 중앙값 −0.11%의 차이가 핵심이다.</b> 전형적인 한 번의 거래는 "
             "거의 본전이지만, 소수의 +50~200%급 큰 상승 거래가 전체 기대값을 끌어올리는 긴 오른쪽 꼬리 분포다. "
             "따라서 한두 종목을 임의로 고른 결과로 ATR 규칙의 성과를 판단하면 표본오차가 매우 크다.</div>")
    atr_basket = pd.DataFrame([
        [1, "−20.55%", "−0.10%", "+54.17%", "49.90%", "27.93%"],
        [5, "−9.57%", "+3.96%", "+25.34%", "65.79%", "4.33%"],
        [10, "−5.75%", "+4.71%", "+19.19%", "74.90%", "0.66%"],
        [20, "−2.77%", "+5.09%", "+15.03%", "84.60%", "0.02%"],
        [50, "+0.05%", "+5.28%", "+11.37%", "95.18%", "0.00%"],
    ], columns=["무작위 거래 수", "하위 5% 결과", "중앙 결과", "상위 5% 결과", "플러스 확률", "−10% 이하 확률"])
    H.append("<h3>S8+S3 동일비중 무작위 바스켓</h3>")
    H.append(tbl(atr_basket))
    H.append("<p>무작위 한 건의 플러스 확률은 49.90%에 불과하지만 10건이면 74.90%, 20건이면 84.60%, "
             "50건이면 95.18%로 높아진다. 이 결과는 ATR 전략의 우위가 높은 단일거래 승률이 아니라 "
             "<b>손실은 제한하고 큰 상승 꼬리를 반복적으로 확보하는 구조</b>에서 나온다는 해석을 지지한다.</p>")
    H.append("<p class='mut'>주의: 이 표는 거래 시점·동시보유·자본 복리를 제거한 평균 거래수익률의 부트스트랩 분포다. "
             "CAGR이나 실제 계좌 경로가 아니며, 포트폴리오 CAGR/MDD는 4·5절의 시간순 재생 결과를 사용해야 한다. "
             "복원추출은 특정 연도나 티커의 출현빈도를 별도로 보정하지 않고 관측된 ATR 채택 거래 풀 자체를 모집단으로 본다.</p>")
    H.append("<h2 id='sec8'>8. 정정 — 거래량 필터의 룩어헤드</h2>")
    H.append("<p>최초 발행본은 RMSE2 권고안의 CAGR을 <b>24.27%</b>로 적었다. 그 값은 "
             "\"거래량 급증 상위 10%\"의 임계값을 <b>전체 표본의 <code>quantile(.9)</code></b>로 잡아 계산한 것이다. "
             "2010~2026 전체를 한 번에 넣고 90분위를 구하면, 2011년의 후보를 판정할 때 2020년의 거래량 분포를 "
             "이미 알고 있는 셈이 된다 — 6절에서 지적한 교차확인 룩어헤드와 정확히 같은 구조다.</p>")
    fix = pd.DataFrame([
        ["기준: 강도순만 (필터 없음)", 12.72, 24.88, 15.42, 17.47, -31.7],
        ["최초 발행본: 전체표본 q90 (룩어헤드)", 20.74, 25.87, 24.62, 24.27, -23.3],
        ["정정: 확장창 q90 (인과적)", 19.61, 19.73, 24.62, 21.97, -23.3],
        ["정정: 같은 날 횡단면 상위10% (채택)", 18.52, 24.79, 24.72, 22.84, -25.6],
        ["참고: 현행 FIFO", 17.23, 22.95, 24.87, 21.61, -25.9],
    ], columns=["임계값 산정 방식", "P1(10-15)", "P2(16-20)", "P3(21-26)", "전체 CAGR%", "MDD전체"])
    H.append(tbl(fix))
    H.append("<div class='warn'><b>룩어헤드가 만든 착시는 CAGR +6.80%p였다</b>(17.47% → 24.27% 중 "
             "실제 효과는 +5.36%p인 22.84%까지). 그래도 필터 자체의 효과는 살아남았다 — 같은 날 후보 안에서만 "
             "판정하는 완전히 인과적인 방식으로도 필터 없는 강도순(17.47%)보다 +5.36%p 높다. "
             "다만 <b>현행 FIFO(21.61%) 대비 개선폭은 +2.66%p에서 +1.23%p로 줄어든다.</b> "
             "권고 방향은 유지되지만 크기는 절반 이하다.</div>")
    H.append("<p>수정 내용: <code>build_best5_aug28_holdings.py</code>의 "
             "<code>add_vol_ratio_filter()</code>가 전체 프레임 <code>quantile(.9)</code> 대신 "
             "<b>같은 진입일 후보 안에서의 백분위 순위</b>로 급증을 판정하도록 바꿨다. 실시간에도 동일하게 "
             "계산되는 값만 쓴다. 대시보드 파이프라인에 반영해 재발행했으며, 2026-08-31 기준 RMSE2 보유 "
             "종목이 실제로 바뀌었다. 기간분할 재생은 이제 "
             "<code>analyze_best5_ranking_variants.py</code>로 재현 가능하다.</p>")
    H.append("<p class='mut'>이 오류는 사후 리뷰에서 발견했다. 6절에서 교차확인 룩어헤드를 잡아내면서 "
             "정작 같은 세션에 도입한 필터의 임계값 산정은 같은 기준으로 점검하지 않았다. "
             "임계값·분위수·정규화처럼 <b>표본 전체를 한 번에 보는 모든 연산</b>이 룩어헤드 후보라는 것을 "
             "점검 목록에 넣는다.</p>")
    H.append("<footer>생성 스크립트 <code>build_journal_analysis_report.py</code>, "
             "<code>analyze_best5_journal.py</code> · 데이터 <code>results/best5_journal_enriched.parquet</code>, "
             "<code>results/best5_candidates_enriched.parquet</code>, <code>results/best5_ranking_subperiods.csv</code>, "
             "<code>results/best5_regime_variants.csv</code>, <code>results/best5_crossconfirm_backward_variants.csv</code>, "
             "<code>results/best5_channel_stoploss_sweep.csv</code>, "
             "<code>results/best5_improved_S8_trades.parquet</code>, <code>results/best5_improved_S3_trades.parquet</code></footer>")
    H.append("</main></div>")

    html = ("<!doctype html><html lang='ko'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Best5 매매일지 사후분석</title></head><body>" + "".join(H) + "</body></html>")
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
