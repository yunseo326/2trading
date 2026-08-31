"""공정 전략 합의순위 78개를 검색·정렬 가능한 HTML로 만든다."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).parent
R = ROOT / "results"
OUT = ROOT / "reports" / "fair_strategy_ranking.html"


def main() -> None:
    rank = pd.read_csv(R / "fair_strategy_consensus_ranking.csv")
    detail = pd.read_csv(R / "fair_strategy_policy_results.csv")
    details = {}
    for key, g in detail.groupby("strategy"):
        details[key] = [{
            "cap": int(x.cap), "priority": x.priority,
            "cagr": round(float(x.cagr_pct), 4), "mdd": round(float(x.max_dd_pct), 4),
            "accepted": int(x.n_accepted), "rank": round(float(x.rank_in_variant), 1),
        } for x in g.itertuples()]
    rows = []
    for x in rank.itertuples():
        rows.append(
            f'<tr class="main" data-key="{escape(x.strategy)}" data-search="{escape(x.label.lower())}">'
            f'<td data-v="{x.consensus_rank}"><b>{int(x.consensus_rank)}</b></td>'
            f'<td>{escape(x.label)}</td>'
            f'<td data-v="{x.avg_rank}">{x.avg_rank:.2f}</td>'
            f'<td data-v="{x.worst_rank}">{x.worst_rank:.0f}</td>'
            f'<td data-v="{x.median_cagr_pct}">{x.median_cagr_pct:.2f}%</td>'
            f'<td data-v="{x.min_cagr_pct}">{x.min_cagr_pct:.2f}%</td>'
            f'<td data-v="{x.max_cagr_pct}">{x.max_cagr_pct:.2f}%</td>'
            f'<td data-v="{x.worst_mdd_pct}">{x.worst_mdd_pct:.2f}%</td>'
            '<td><button class="expand">4조건 보기</button></td></tr>'
            f'<tr class="sub" data-parent="{escape(x.strategy)}"><td colspan="9"><div class="detail"></div></td></tr>'
        )
    template = r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>공정 전략 전체 78개 순위</title><style>
:root{--bg:#f6f8fb;--surface:#fff;--text:#172033;--muted:#64748b;--line:#dce2ea;--blue:#2563eb;--top:#eef8ef}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans KR",sans-serif;line-height:1.5}.wrap{max-width:1260px;margin:auto;padding:32px 16px 80px}nav{display:flex;gap:16px;margin-bottom:20px}a{color:var(--blue)}h1{margin:0}.muted{color:var(--muted)}.note{background:#fff8df;border:1px solid #dfc56d;border-radius:10px;padding:14px;margin:18px 0}.tools{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}input,select,button{font:inherit;padding:8px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--text)}input{min-width:280px}.scroll{overflow:auto;border:1px solid var(--line);border-radius:10px;background:var(--surface)}table{border-collapse:collapse;width:100%;min-width:960px;font-size:13px}th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}th{position:sticky;top:0;background:#eef2f7;cursor:pointer;user-select:none}th:nth-child(2),td:nth-child(2){text-align:left}.main.top5{background:var(--top)}.sub{display:none;background:#f8fafc}.sub.open{display:table-row}.detail-grid{display:grid;grid-template-columns:repeat(4,minmax(180px,1fr));gap:8px;text-align:left}.cell{border:1px solid var(--line);border-radius:8px;padding:9px;background:#fff}.arrow{font-size:10px;color:var(--blue)}@media(max-width:700px){.wrap{padding:20px 8px 60px}.detail-grid{grid-template-columns:1fr 1fr}}
</style></head><body><div class="wrap"><nav><a href="current-best5-dashboard.html">공정 Best5 현황</a><a href="research-archive.html">과거 기록</a></nav><h1>공정 전략 전체 78개 순위</h1><p class="muted">2010-01-01~2026-08-10 · 5/10종목 × FIFO/자연 신호강도 네 조건의 합의 순위</p><div class="note">합의순위는 네 조건의 순위를 평균한 값으로 정렬합니다. 특정 조건의 최고 CAGR만 고르는 방식이 아닙니다. 표 제목을 누르면 해당 열로 오름차순·내림차순 정렬됩니다.</div><div class="tools"><input id="q" type="search" placeholder="전략명 검색"><select id="family"><option value="">전체 전략</option><option value="Top5">Top5</option><option value="below">below</option><option value="above">above</option><option value="접촉">접촉·패턴</option></select><button id="reset">합의순위로 초기화</button><span id="count"></span></div><div class="scroll"><table id="ranking"><thead><tr><th data-col="0">합의순위 <span class="arrow"></span></th><th data-col="1">전략 <span class="arrow"></span></th><th data-col="2">평균순위 <span class="arrow"></span></th><th data-col="3">최악순위 <span class="arrow"></span></th><th data-col="4">CAGR 중앙 <span class="arrow"></span></th><th data-col="5">CAGR 최소 <span class="arrow"></span></th><th data-col="6">CAGR 최대 <span class="arrow"></span></th><th data-col="7">최악 MDD <span class="arrow"></span></th><th>세부</th></tr></thead><tbody>__ROWS__</tbody></table></div></div><script>
const details=__DETAILS__;const tbody=document.querySelector('tbody');let asc=true,last=0;
function mainRows(){return [...tbody.querySelectorAll('tr.main')]}
function value(row,col){const cell=row.children[col];const v=cell.dataset.v;return v!==undefined?Number(v):cell.textContent.trim().toLowerCase()}
function sortBy(col,force){if(force!==undefined)asc=force;else asc=last===col?!asc:true;last=col;const rows=mainRows();rows.sort((a,b)=>{let x=value(a,col),y=value(b,col);return (typeof x==='number'?x-y:String(x).localeCompare(String(y),'ko'))*(asc?1:-1)});rows.forEach(r=>{tbody.append(r);tbody.append(tbody.querySelector(`tr.sub[data-parent="${CSS.escape(r.dataset.key)}"]`))});document.querySelectorAll('.arrow').forEach(x=>x.textContent='');const a=document.querySelector(`th[data-col="${col}"] .arrow`);if(a)a.textContent=asc?'▲':'▼'}
document.querySelectorAll('th[data-col]').forEach(th=>th.onclick=()=>sortBy(Number(th.dataset.col)));
function renderDetail(key){return '<div class="detail-grid">'+details[key].map(x=>`<div class="cell"><b>${x.cap}종목 · ${x.priority==='fifo'?'FIFO':'자연강도'}</b><br>CAGR ${x.cagr.toFixed(2)}% · MDD ${x.mdd.toFixed(2)}%<br>조건 내 순위 ${x.rank}위 · 채택 ${x.accepted.toLocaleString()}</div>`).join('')+'</div>'}
document.querySelectorAll('.expand').forEach(btn=>btn.onclick=()=>{const r=btn.closest('tr'),sub=tbody.querySelector(`tr.sub[data-parent="${CSS.escape(r.dataset.key)}"]`);sub.classList.toggle('open');if(sub.classList.contains('open'))sub.querySelector('.detail').innerHTML=renderDetail(r.dataset.key)});
function filter(){const q=document.querySelector('#q').value.toLowerCase(),f=document.querySelector('#family').value.toLowerCase();let n=0;mainRows().forEach(r=>{const ok=r.dataset.search.includes(q)&&r.textContent.toLowerCase().includes(f);r.style.display=ok?'':'none';const sub=tbody.querySelector(`tr.sub[data-parent="${CSS.escape(r.dataset.key)}"]`);if(!ok)sub.classList.remove('open');if(ok)n++});document.querySelector('#count').textContent=`${n}개 표시`}
document.querySelector('#q').oninput=filter;document.querySelector('#family').onchange=filter;document.querySelector('#reset').onclick=()=>{document.querySelector('#q').value='';document.querySelector('#family').value='';filter();sortBy(0,true)};
mainRows().slice(0,5).forEach(r=>r.classList.add('top5'));sortBy(0,true);filter();
</script></body></html>'''
    html = template.replace("__ROWS__", "".join(rows)).replace(
        "__DETAILS__", json.dumps(details, ensure_ascii=False, separators=(",", ":")))
    OUT.write_text(html, encoding="utf-8")
    print(f"rows={len(rank)} detail={len(detail)} size={OUT.stat().st_size:,}")


if __name__ == "__main__":
    main()
