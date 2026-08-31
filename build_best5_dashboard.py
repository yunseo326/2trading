"""동일기간 전체 실험 Best5의 현재 스냅샷과 과거 20개 사례 페이지를 만든다."""

from __future__ import annotations

import json
import random
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_feature_combinations import atom_mask


ROOT = Path(__file__).parent
R = ROOT / "results"
REPORTS = ROOT / "reports"
CACHE = ROOT / "cache" / "prices_long"
END = pd.Timestamp("2026-08-10")
SEED = 20260830
BEST5 = [
    ("top5_S8_solo", "S8 변동성 돌파 단독", 10, "s8", "natural_strength"),
    ("baseline_below", "RMSE×2 하단 기준선", 5, "below2", "fifo"),
    ("top5_S3_solo", "S3 Darvas Box 단독", 10, "s3", "natural_strength"),
    ("top5_S13_solo", "S13 NR7 단독", 10, "s13", "natural_strength"),
    ("combo_45_below", "하단 전환선·기준선 + 피보나치", 5, "combo45", "fifo"),
]
RULES = {
    "below2": "RMSE 하단 2.0배 이탈 후 다음 날 시가 진입. 고정 손절 없음. 채널 중심선 복귀 확인 다음 날 시가 청산, 미복귀 시 60봉 종가 청산.",
    "s13": "전일 NR7이고 종가가 전일 고가를 돌파하면 다음 날 시가 진입. ATR×2.5(최소 2.5%) 손절, 손실폭의 2배 목표, 최대 60봉.",
    "s8": "종가가 시가+전일 변동폭×0.5를 넘으면 다음 날 시가 진입. ATR×2.5(최소 2.5%) 손절, 손실폭의 4배 목표, 최대 60봉.",
    "s3": "종가가 전일 기준 20일 고가를 돌파하면 다음 날 시가 진입. Darvas 하단과 ATR 손절 중 더 낮은 값, 손실폭의 3배 목표, 최대 60봉.",
    "combo45": "RMSE×2 하단 신호 중 전환선·기준선과 피보나치 조건을 통과한 거래. 손절·청산은 하단 기준선과 동일.",
    "combo53": "RMSE×2 하단 신호 중 일목구름과 전환선·기준선 조건을 통과한 거래. 손절·청산은 하단 기준선과 동일.",
    "touch": "RMSE×1.5 하단 첫 접촉이며 이탈폭 10% 이하. 고정 손절 없음. 채널 복귀 또는 60봉에서 청산.",
}


def load_price(ticker: str) -> pd.DataFrame | None:
    p = CACHE / f"{ticker}_1d_max.parquet"
    if not p.exists():
        return None
    d = pd.read_parquet(p).sort_index()
    d.index = pd.to_datetime(d.index).tz_localize(None)
    return d.rename(columns={c: str(c).title() for c in d.columns}).loc[:END]


def sources() -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    below_all = pd.read_csv(R / "long_channel_2010_2026_backtest_below.csv",
                            parse_dates=["event_date", "entry_date", "exit_date"])
    below2 = below_all[(below_all.channel == "rmse") & (below_all.mult == 2.0)].copy()
    features = pd.read_parquet(R / "features_1d_long_2010_2026.parquet")
    analysis = pd.read_csv(R / "feature_combinations_oos.csv")
    meta = json.loads((R / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    atoms = {a["name"]: a for a in meta["below"]["atoms"]}
    cols = sorted({a["col"] for a in atoms.values()})
    merged = below2.merge(features[["ticker", "bar_idx", *cols]],
                          on=["ticker", "bar_idx"], how="left", validate="many_to_one")

    def combo(idx: int) -> pd.DataFrame:
        row = analysis.loc[idx]
        mask = pd.Series(True, index=merged.index)
        for name in (x.strip() for x in row.combination.split("+")):
            mask &= atom_mask(merged, atoms[name])
        return merged.loc[mask, below2.columns].copy()

    touch = below_all[(below_all.channel == "rmse") & (below_all.mult == 1.5)
                      & (below_all.dev_pct <= 10)].copy()
    scores = pd.read_parquet(R / "top5_natural_strength_scores.parquet")
    scores["event_date"] = pd.to_datetime(scores.event_date)
    top = {}
    for code in ("S8", "S13", "S3"):
        d = pd.read_parquet(R / f"top5_{code.lower()}_2010_2026_trades.parquet")
        for col in ("event_date", "entry_date", "exit_date"): d[col] = pd.to_datetime(d[col])
        sc = scores[scores.code == code][["ticker", "event_date", "selection_score"]]
        top[code.lower()] = d.merge(sc, on=["ticker", "event_date"], how="left")
    return {"below2": below2, "s8": top["s8"], "s13": top["s13"], "s3": top["s3"],
            "combo45": combo(45), "combo53": combo(53), "touch": touch}, features


def current_frames(data: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    candidates, holdings = [], []
    for key, label, cap, source, priority in BEST5:
        d = data[source].copy()
        if source in ("s8", "s13", "s3"):
            open_mask = (d.exit_date == END) & (d.exit_reason == "horizon") & ((END - d.entry_date).dt.days < 100)
        else:
            open_mask = d.data_truncated.astype(str).str.lower().eq("true")
        active = d.loc[open_mask].sort_values(["entry_date", "ticker"]).drop_duplicates("ticker")
        if "selection_score" not in active: active["selection_score"] = active.dev_pct.abs()
        for r in active.itertuples():
            last = float(getattr(r, "exit_price", r.entry_price * (1 + r.return_pct / 100)))
            row = {"strategy": label, "ticker": r.ticker, "entry_date": r.entry_date,
                   "entry": float(r.entry_price), "last": last,
                   "return_pct": float(r.return_pct), "exit_rule": "진행 중", "cap": cap}
            if source in ("s8", "s13", "s3"):
                rr = {"s8": 4, "s13": 2, "s3": 3}[source]
                row.update(stop=float(r.stop_price),
                           target=float(r.entry_price + rr * (r.entry_price - r.stop_price)))
            else:
                row.update(stop=np.nan, target=np.nan)
            row["selection_score"] = float(getattr(r, "selection_score", abs(getattr(r, "dev_pct", 0))))
            candidates.append(row)
        chosen = candidates[-len(active):] if len(active) else []
        if priority == "natural_strength": chosen = sorted(chosen, key=lambda x: x["selection_score"], reverse=True)
        holdings.extend(chosen[:cap])
    return pd.DataFrame(candidates), pd.DataFrame(holdings)


def chart(ticker: str, r: pd.Series, source: str, event_lookup: pd.DataFrame) -> str:
    d = load_price(ticker)
    if d is None:
        return "<p>가격 없음</p>"
    e0, e1 = pd.Timestamp(r.event_date), pd.Timestamp(r.exit_date)
    a = max(0, d.index.searchsorted(e0) - 18)
    b = min(len(d), d.index.searchsorted(e1, side="right") + 5)
    f = d.iloc[a:b]
    w, h, p = 760, 265, 40
    exit_px = float(r.entry_price * (1 + r.return_pct / 100))
    refs = [float(f.Low.min()), float(f.High.max()), float(r.entry_price), exit_px]
    stop = target = trend = np.nan
    if source in ("s8", "s13", "s3"):
        rr={"s8":4,"s13":2,"s3":3}[source]
        stop = float(r.stop_price); target = float(r.entry_price + rr * (r.entry_price-r.stop_price)); refs += [stop,target]
    else:
        hit = event_lookup[(event_lookup.ticker == ticker) & (event_lookup.date == e0)
                           & (event_lookup.channel == "rmse")]
        if not hit.empty:
            trend = float(hit.iloc[0].trend_price); refs.append(trend)
    lo, hi = min(refs), max(refs); m = max((hi-lo)*.05, hi*.004); lo -= m; hi += m
    X = lambda i: p + i*(w-2*p)/max(len(f)-1,1)
    Y = lambda v: h-p-(v-lo)*(h-2*p)/max(hi-lo,1e-9)
    body=[]; bw=max(1.5,min(6,(w-2*p)/max(len(f),1)*.55))
    for i,q in enumerate(f.itertuples()):
        c="#16a34a" if q.Close>=q.Open else "#dc2626"
        body += [f'<line x1="{X(i):.1f}" y1="{Y(q.High):.1f}" x2="{X(i):.1f}" y2="{Y(q.Low):.1f}" stroke="{c}"/>',
                 f'<rect x="{X(i)-bw/2:.1f}" y="{min(Y(q.Open),Y(q.Close)):.1f}" width="{bw:.1f}" height="{max(abs(Y(q.Open)-Y(q.Close)),1):.1f}" fill="{c}"/>']
    lines=[]
    for val,c,label in [(r.entry_price,"#2563eb","진입"),(stop,"#dc2626","손절"),(target,"#7c3aed","목표"),(trend,"#059669","초기 채널중심")]:
        if np.isfinite(val):
            lines += [f'<line x1="{p}" y1="{Y(val):.1f}" x2="{w-p}" y2="{Y(val):.1f}" stroke="{c}" stroke-dasharray="5 4"/>',
                      f'<text x="{w-p+3}" y="{Y(val)+4:.1f}" fill="{c}" font-size="10">{label}</text>']
    def mark(date,c,label):
        i=min(len(f)-1,max(0,f.index.searchsorted(pd.Timestamp(date))))
        return f'<line x1="{X(i):.1f}" y1="{p}" x2="{X(i):.1f}" y2="{h-p}" stroke="{c}" stroke-width="2"/><text x="{X(i)+3:.1f}" y="{p+11}" font-size="10" fill="{c}">{label}</text>'
    return f'<svg viewBox="0 0 {w+45} {h}"><rect width="100%" height="100%" fill="var(--surface)"/>{"".join(body+lines)}{mark(r.entry_date,"#2563eb","진입")}{mark(r.exit_date,"#111827","청산")}</svg>'


STYLE=""":root{--bg:#f6f8fb;--surface:#fff;--text:#172033;--muted:#64748b;--border:#dce2ea;--blue:#2563eb}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans KR',sans-serif;line-height:1.55}.wrap{max-width:1180px;margin:auto;padding:32px 18px 80px}a{color:var(--blue)}nav{display:flex;gap:16px;margin-bottom:22px}h1{margin:0 0 6px}.muted{color:var(--muted)}.note,.card,details{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px}.note{border-color:#dfc56d;background:#fff8df}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}.scroll{overflow:auto;border:1px solid var(--border);border-radius:10px;background:var(--surface)}table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:9px;border-bottom:1px solid var(--border);text-align:right;white-space:nowrap}th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}.samples{display:grid;gap:12px}summary{cursor:pointer;font-weight:700}.meta{display:flex;gap:14px;flex-wrap:wrap;color:var(--muted);font-size:13px;margin-top:8px}svg{width:100%;min-width:620px;margin-top:10px}@media(max-width:650px){.wrap{padding:20px 10px 60px}}"""


def rows(df: pd.DataFrame) -> str:
    if df.empty: return '<tr><td colspan="9">해당 종목 없음</td></tr>'
    out=[]
    for r in df.itertuples():
        out.append(f'<tr><td>{escape(r.strategy)}</td><td><b>{escape(r.ticker)}</b></td><td>{pd.Timestamp(r.entry_date).date()}</td><td>{r.entry:.2f}</td><td>{r.last:.2f}</td><td>{"–" if pd.isna(r.stop) else f"{r.stop:.2f}"}</td><td>{"채널복귀" if pd.isna(r.target) else f"{r.target:.2f}"}</td><td>{r.return_pct:+.2f}%</td></tr>')
    return ''.join(out)


def build() -> None:
    data,_ = sources(); candidates, holdings = current_frames(data)
    event_lookup = pd.read_parquet(R / "events_1d_long_2010_2026.parquet")
    event_lookup["date"] = pd.to_datetime(event_lookup.date)
    best = pd.read_csv(R / "max_cagr_strategy_ranking.csv").set_index("strategy")
    cards=[]; samples=[]; rng=random.Random(SEED)
    for key,label,cap,source,priority in BEST5:
        b=best.loc[key]
        cards.append(f'<div class="card"><b>최대 CAGR {int(b.max_cagr_rank)}위 · {escape(label)}</b><p>{int(b.cap)}종목 · {"FIFO" if b.priority=="fifo" else "자연강도"} · CAGR {b.cagr_pct:.2f}% · MDD {b.max_dd_pct:.2f}%</p><p>{escape(RULES[source])}</p></div>')
        d=data[source]
        idxs=rng.sample(range(len(d)),min(20,len(d))); blocks=[]
        for n,i in enumerate(idxs,1):
            r=d.iloc[i]; exit_px=r.entry_price*(1+r.return_pct/100)
            is_top=source in ('s8','s13','s3'); rr={'s8':4,'s13':2,'s3':3}.get(source)
            stop_txt=f'{r.stop_price:.2f}' if is_top else '없음'
            target_txt=f'{r.entry_price+rr*(r.entry_price-r.stop_price):.2f}' if is_top else '채널 복귀'
            blocks.append(f'<details><summary>{n}. {escape(r.ticker)} · {pd.Timestamp(r.entry_date).date()} · {r.return_pct:+.2f}% · {escape(r.exit_reason)}</summary><div class="meta"><span>진입 {r.entry_price:.2f}</span><span>손절 {stop_txt}</span><span>목표 {target_txt}</span><span>청산 {exit_px:.2f}</span></div>{chart(r.ticker,r,source,event_lookup)}</details>')
        samples.append(f'<h3>{escape(label)}</h3><div class="samples">{"".join(blocks)}</div>')
    head='<tr><th>전략</th><th>티커</th><th>진입일</th><th>진입</th><th>현재/말일</th><th>손절</th><th>목표/청산규칙</th><th>수익률</th></tr>'
    html=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 전략 스크리닝과 매매 사례</title><style>{STYLE}</style></head><body><div class="wrap"><nav><a href="fair-strategy-ranking.html">전체 78개 최대 CAGR 순위</a><a href="research-archive.html">과거 기록</a></nav><h1>전체 실험 최대 CAGR Best5</h1><p class="muted">동일 검증기간 2010-01-01~2026-08-10 · 각 전략의 5/10종목×FIFO/자연강도 중 최대 CAGR · 화면 기준일 2026-08-10</p><div class="note"><b>모의 스크리닝:</b> 실제 계좌 보유가 아닙니다. 각 전략에서 최대 CAGR이 나온 보유 수와 선택법을 그대로 적용했습니다. 고정 손절이 없는 하단 전략은 손절 칸을 ‘없음’으로 표시합니다.</div><h2>전략과 최대 조건</h2><div class="cards">{''.join(cards)}</div><h2>전체 활성 스크리닝 후보</h2><div class="scroll"><table><thead>{head}</thead><tbody>{rows(candidates)}</tbody></table></div><h2>최대 조건 적용 모의 보유 종목</h2><div class="scroll"><table><thead>{head}</thead><tbody>{rows(holdings)}</tbody></table></div><h2>과거 무작위 매매 차트 — 전략별 20개</h2><p class="muted">고정 seed={SEED}. S8·S3·S13은 손절·목표선을 표시합니다. RMSE 하단 조합은 고정 손절/목표가 없으며 초록 점선은 신호 당시 채널 중심 참고값입니다.</p>{''.join(samples)}</div></body></html>'''
    REPORTS.mkdir(exist_ok=True)
    html=html.replace('<nav><a href="fair-strategy-ranking.html">', '<nav><a href="best5-recommendation-manager.html">최근 7일 추천·보유 관리</a><a href="fair-strategy-ranking.html">')
    html=html.replace('<nav><a href="best5-recommendation-manager.html">', '<nav><a href="best5-trade-journal.html">실제 체결 매매일지·6개월 보유</a><a href="best5-recommendation-manager.html">')
    (REPORTS/"current_best5_dashboard.html").write_text(html,encoding="utf-8")
    candidates.to_csv(R/"best5_current_candidates.csv",index=False)
    holdings.to_csv(R/"best5_current_holdings.csv",index=False)
    print(f"candidates={len(candidates)} holdings={len(holdings)} html={len(html):,}")


def archive() -> None:
    items=[("comprehensive-report.html","기존 종합 연구보고서"),("backtest-returns.html","초기 수익률 백테스트"),("combination-backtest.html","조합 체결 백테스트"),("feature-combinations.html","선행지표 조합"),("p1-p2-leading-indicators.html","P1·P2 선행지표"),("window-grid-robustness.html","채널 창 강건성"),("current-signals.html","기존 채널 스크리너 스냅샷")]
    cards=''.join(f'<div class="card"><h3><a href="{u}">{escape(t)}</a></h3><p>연구 당시 결과와 가정을 수정하지 않고 보존합니다.</p></div>' for u,t in items)
    h=f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>과거 연구 기록</title><style>{STYLE}</style></head><body><div class="wrap"><nav><a href="current-best5-dashboard.html">현재 Best5 조사</a></nav><h1>과거 연구 기록</h1><p class="muted">기존 페이지 원본을 보존한 아카이브입니다.</p><div class="cards">{cards}</div></div></body></html>'
    (REPORTS/"research_archive.html").write_text(h,encoding="utf-8")


if __name__=="__main__": build(); archive()
