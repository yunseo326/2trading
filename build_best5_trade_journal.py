"""최대 CAGR Best5의 실제 포트폴리오 수락 거래 매매일지 생성."""
from __future__ import annotations

import heapq
import json
from pathlib import Path

import numpy as np
import pandas as pd

from fair_strategy_ranking import END, datasets

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
STARTING_CAPITAL = 100_000.0
BEST5 = [
    ("top5_S8_solo", "S8 변동성 돌파", 10, "natural_strength"),
    ("baseline_below", "RMSE×2 하단 기준선", 5, "fifo"),
    ("top5_S3_solo", "S3 Darvas Box", 10, "natural_strength"),
    ("top5_S13_solo", "S13 NR7", 10, "natural_strength"),
    ("combo_45_below", "전환선·기준선+피보나치", 5, "fifo"),
]


def replay(strategy: str, label: str, trades: pd.DataFrame, cap: int, priority: str):
    d = trades.copy().sort_values("entry_date")
    if "selection_score" not in d:
        d["selection_score"] = d.dev_pct.abs()
    d["selection_score"] = d.selection_score.fillna(d.dev_pct.abs())
    capital = cash = STARTING_CAPITAL
    heap, active, accepted = [], set(), []
    rejected_duplicate = rejected_capacity = rejected_cash = seq = 0
    reentries: dict[str, int] = {}
    for day, candidates in d.groupby("entry_date", sort=True):
        while heap and heap[0][0] <= day:
            _, size, ret, _, ticker = heapq.heappop(heap)
            pnl = size * ret / 100
            capital += pnl; cash += size + pnl; active.discard(ticker)
        if priority == "natural_strength":
            candidates = candidates.sort_values(["selection_score", "ticker"], ascending=[False, True], na_position="last")
        else:
            candidates = candidates.sort_values("ticker")
        for rank, (_, tr) in enumerate(candidates.iterrows(), 1):
            ticker = str(tr.ticker)
            if ticker in active:
                rejected_duplicate += 1; continue
            if len(active) >= cap:
                rejected_capacity += 1; continue
            size = capital * (0.20 if cap == 5 else 0.10)
            if cash < size:
                rejected_cash += 1; continue
            cash -= size; seq += 1; active.add(ticker)
            ret = float(tr.return_pct); pnl = size * ret / 100
            entry_px = float(getattr(tr, "entry_price", np.nan))
            exit_px = float(getattr(tr, "exit_price", np.nan))
            if not np.isfinite(exit_px) and np.isfinite(entry_px):
                exit_px = entry_px * (1 + ret / 100)
            heapq.heappush(heap, (tr.exit_date, size, ret, seq, ticker))
            reentries[ticker] = reentries.get(ticker, 0) + 1
            accepted.append({
                "_seq": seq,
                "strategy": strategy, "strategy_label": label, "selection": priority,
                "ticker": ticker, "event_date": str(pd.Timestamp(tr.event_date).date()),
                "entry_date": str(pd.Timestamp(tr.entry_date).date()), "exit_date": str(pd.Timestamp(tr.exit_date).date()),
                "entry_price": entry_px, "exit_price": exit_px,
                "return_pct": ret, "allocation": size, "pnl": pnl,
                "exit_reason": str(getattr(tr, "exit_reason", "")),
                "strength": float(tr.selection_score) if pd.notna(tr.selection_score) else None,
                "same_day_candidate_rank": rank, "ticker_entry_no": reentries[ticker],
            })
    open_sequences = {x[3] for x in heap}
    for row in accepted:
        row["open_at_end"] = row["_seq"] in open_sequences
        del row["_seq"]
    return accepted, {"strategy": label, "selection": priority, "cap": cap, "candidates": len(d),
                      "accepted": len(accepted), "rejected_duplicate": rejected_duplicate,
                      "rejected_capacity": rejected_capacity, "rejected_cash": rejected_cash}


def main():
    ds = datasets(); journal, summary = [], []
    for key, label, cap, priority in BEST5:
        rows, stats = replay(key, label, ds[key][1], cap, priority)
        journal.extend(rows); summary.append(stats)
    frame = pd.DataFrame(journal)
    frame.to_csv(RESULTS / "best5_accepted_trade_journal.csv", index=False, encoding="utf-8-sig")
    page_frame = (frame.sort_values("entry_date", ascending=False)
                  .groupby("strategy", sort=False, group_keys=False).head(20)
                  .sort_values("entry_date", ascending=False).reset_index(drop=True))
    page_frame.to_csv(RESULTS / "best5_trade_journal_sample100.csv", index=False, encoding="utf-8-sig")
    six_month, six_start = [], END - pd.DateOffset(months=6)
    for key, label, cap, _ in BEST5:
        source = ds[key][1]
        source = source[(source.entry_date >= six_start) & (source.entry_date <= END)]
        rows, _ = replay(key, label, source, cap, "natural_strength")
        six_month.extend(x for x in rows if x["open_at_end"])
    six_frame = pd.DataFrame(six_month).sort_values(["strategy_label", "strength"], ascending=[True, False])
    six_frame.to_csv(RESULTS / "best5_six_month_natural_current_holdings.csv", index=False, encoding="utf-8-sig")
    safe_journal = json.loads(page_frame.to_json(orient="records", force_ascii=False))
    data = json.dumps(safe_journal, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    sums = json.dumps(summary, ensure_ascii=False, separators=(",", ":"))
    html = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 실제 체결 매매일지</title><style>body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans KR",sans-serif;background:#f6f8fb;color:#172033;margin:0}.wrap{max-width:1450px;margin:auto;padding:28px 14px 70px}a{color:#2563eb}.note,.card{background:#fff;border:1px solid #dce2ea;border-radius:10px;padding:12px}.note{background:#fff8df;border-color:#dfc56d}.cards,.tools{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}.card{min-width:220px}.scroll{overflow:auto;background:#fff;border:1px solid #dce2ea;border-radius:10px}table{border-collapse:collapse;width:100%;min-width:1450px;font-size:12px}th,td{padding:7px;border-bottom:1px solid #e5e7eb;text-align:right;white-space:nowrap}th:nth-child(-n+6),td:nth-child(-n+6){text-align:left}input,select,button{font:inherit;padding:7px;border:1px solid #cbd5e1;border-radius:7px;background:#fff}.group td{background:#eef2ff!important;font-weight:700;text-align:left!important}</style></head><body><div class="wrap"><nav><a href="current-best5-dashboard.html">Best5</a> · <a href="best5-recommendation-manager.html">최근 추천 관리</a></nav><h1>Best5 실제 체결 매매일지</h1><p class="note"><b>재매수 규칙:</b> 같은 티커 보유 중 재신호는 거절합니다. 청산일에는 청산을 먼저 반영하므로 같은 날 재진입할 수 있습니다. 추가매수(피라미딩)는 없습니다. 자연강도는 전체 기간을 강도순으로 바꾸는 것이 아니라, 진입일이 같은 후보끼리 슬롯을 다툴 때만 적용됩니다. 이 보고서의 FIFO는 같은 날 티커 알파벳순인 결정론적 기준입니다.</p><div class="cards" id="cards"></div><div class="tools"><input id="q" type="search" placeholder="티커·전략 검색"><select id="st"><option value="">전체 전략</option></select><select id="sort"><option value="recent">최근 체결 순</option><option value="old">과거 체결 순</option><option value="strength">강도 높은 순</option><option value="return">수익률 높은 순</option><option value="ticker">티커 순</option></select><select id="grp"><option value="mixed">섞어 보기</option><option value="ticker">같은 종목끼리 묶기</option><option value="strategy">같은 전략끼리 묶기</option></select><select id="limit"><option value="100">100개</option><option value="500">500개</option><option value="all">전체</option></select></div><p id="count"></p><div class="scroll"><table><thead><tr><th>전략</th><th>선택</th><th>티커</th><th>신호일</th><th>진입일</th><th>청산일</th><th>진입</th><th>청산</th><th>수익률</th><th>배분금</th><th>손익</th><th>청산사유</th><th>강도</th><th>동일일 후보순위</th><th>티커 N번째 진입</th></tr></thead><tbody id="tb"></tbody></table></div></div><script>const R=__DATA__,S=__SUM__;const E=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),M=x=>x==null||!Number.isFinite(+x)?'–':Number(x).toFixed(2);cards.innerHTML=S.map(x=>`<div class=card><b>${E(x.strategy)}</b><br>${x.selection==='natural_strength'?'자연강도':'동일일 티커순'} · ${x.cap}종목<br>수락 ${x.accepted.toLocaleString()} · 보유중 중복거절 ${x.rejected_duplicate.toLocaleString()}<br>슬롯거절 ${x.rejected_capacity.toLocaleString()}</div>`).join('');[...new Map(R.map(x=>[x.strategy,x.strategy_label]))].forEach(([v,t])=>st.add(new Option(t,v)));function draw(){let z=q.value.toLowerCase(),a=R.filter(x=>(!st.value||x.strategy===st.value)&&(`${x.ticker} ${x.strategy_label}`.toLowerCase().includes(z)));const cmp=(a,b)=>sort.value==='old'?a.entry_date.localeCompare(b.entry_date):sort.value==='strength'?((b.strength??-Infinity)-(a.strength??-Infinity)):sort.value==='return'?b.return_pct-a.return_pct:sort.value==='ticker'?a.ticker.localeCompare(b.ticker):b.entry_date.localeCompare(a.entry_date);if(grp.value==='ticker')a.sort((x,y)=>x.ticker.localeCompare(y.ticker)||cmp(x,y));else if(grp.value==='strategy')a.sort((x,y)=>x.strategy_label.localeCompare(y.strategy_label)||cmp(x,y));else a.sort(cmp);let total=a.length;if(limit.value!=='all')a=a.slice(0,+limit.value);tb.innerHTML='';let last='';a.forEach(x=>{let g=grp.value==='ticker'?x.ticker:grp.value==='strategy'?x.strategy_label:'';if(g&&g!==last){tb.insertAdjacentHTML('beforeend',`<tr class=group><td colspan=15>${E(g)}</td></tr>`);last=g}tb.insertAdjacentHTML('beforeend',`<tr><td>${E(x.strategy_label)}</td><td>${x.selection==='natural_strength'?'자연강도':'동일일 티커순'}</td><td><b>${x.ticker}</b></td><td>${x.event_date}</td><td>${x.entry_date}</td><td>${x.exit_date}</td><td>${M(x.entry_price)}</td><td>${M(x.exit_price)}</td><td>${M(x.return_pct)}%</td><td>${M(x.allocation)}</td><td>${M(x.pnl)}</td><td>${E(x.exit_reason)}</td><td>${M(x.strength)}</td><td>${x.same_day_candidate_rank}</td><td>${x.ticker_entry_no}</td></tr>`)});count.textContent=`전체 ${total.toLocaleString()}건 중 ${a.length.toLocaleString()}건 표시`}q.oninput=draw;st.onchange=draw;sort.onchange=draw;grp.onchange=draw;limit.onchange=draw;draw();</script></body></html>'''.replace("__DATA__", data).replace("__SUM__", sums)
    holding_rows = "".join(f"<tr><td>{x.strategy_label}</td><td><b>{x.ticker}</b></td><td>{x.entry_date}</td><td>{x.entry_price:.2f}</td><td>{x.exit_price:.2f}</td><td>{x.return_pct:+.2f}%</td><td>{x.strength:.2f}</td><td>{int(x.ticker_entry_no)}</td></tr>" for x in six_frame.itertuples())
    holding_block = f'<h2>최근 6개월 자연강도 매매 시 2026-08-10 보유 종목</h2><p>기간 {six_start.date()}~{END.date()} · Best5 전략별 독립 포트폴리오 · 모든 전략 자연강도 우선 · 같은 전략 안에서 보유 중 추가매수 없음 · 총 {len(six_frame)}포지션</p><div class="scroll"><table><thead><tr><th>전략</th><th>티커</th><th>진입일</th><th>진입가</th><th>8/10 가격</th><th>평가수익률</th><th>자연강도</th><th>해당 티커 N번째 진입</th></tr></thead><tbody>{holding_rows}</tbody></table></div>'
    html = html.replace("<h1>Best5 실제 체결 매매일지</h1>", "<h1>Best5 실제 체결 매매일지</h1><p>화면에는 각 전략의 최근 실제 수락 거래 20건씩, 총 100건을 표시합니다. 상단 수락·거절 통계는 전체 백테스트 기준입니다.</p>" + holding_block)
    (REPORTS / "best5-trade-journal.html").write_text(html, encoding="utf-8")
    print(f"accepted={len(frame):,} page_sample={len(page_frame)} six_month_holdings={len(six_frame)} html={len(html):,}")


if __name__ == "__main__":
    main()
