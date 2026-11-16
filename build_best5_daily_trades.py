"""Render a standalone six-month journal from the validated daily snapshot."""
from __future__ import annotations
import json
import re
from pathlib import Path
from best5_dashboard import atomic_text
from report_design import CSS,FONTS,TRADE_STATUS_CSS

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'reports/best5-daily-dashboard.html'
OUT=ROOT/'reports/best5-daily-trades.html'


def load_snapshot():
    html=SOURCE.read_text(encoding='utf-8')
    match=re.search(r'<script id="payload" type="application/json">(.*?)</script>',html,re.S)
    if not match:raise ValueError('검증된 대시보드 원장 데이터가 없습니다.')
    source=json.loads(match.group(1))
    validation=json.loads((ROOT/'results/best5_dashboard_validation.json').read_text(encoding='utf-8'))
    if validation['as_of']!=source['as_of'] or validation['nav_error']>1e-5:
        raise ValueError('대시보드와 매매 내역의 검증 기준일이 일치하지 않습니다.')
    if len({x['id'] for x in source['journal']})!=len(source['journal']):raise ValueError('거래 식별자가 중복됩니다.')
    for row in source['journal']:
        if row['open_at_end'] and (row['exit_date'] is not None or row['exit_price'] is not None):
            raise ValueError('보유 포지션에 청산일 또는 청산가가 들어 있습니다.')
    return {k:source[k] for k in ('as_of','fixed_start','six_month_start','journal','validation')}


def render(snapshot):
    data=json.dumps(snapshot,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('</','<\\/')
    css=CSS+TRADE_STATUS_CSS+'''
.tools{display:flex;flex-wrap:wrap;gap:9px;margin:20px 0}input,select,button{font:inherit;padding:9px 12px;border:1px solid var(--line);border-radius:7px;background:var(--surface);color:var(--ink)}button{cursor:pointer}input[type=search]{min-width:220px}.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:22px 0}.metrics>div{padding:16px;border:1px solid var(--line);border-radius:8px}.metrics b{display:block;font-size:23px}.metrics span,.small{font-size:12px;color:var(--muted)}.scroll{overflow:auto;border:1px solid var(--line);border-radius:9px}.scroll table{min-width:1390px;font-size:12px}th,td{white-space:nowrap;padding:10px}td:nth-child(-n+5),th:nth-child(-n+5){text-align:left}.note{padding:15px;border:1px solid var(--line);border-radius:8px;margin:18px 0}.pos{color:var(--pos)}.neg{color:var(--neg)}
'''
    return '''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 최근 6개월 매매 내역</title>'''+FONTS+'<style>'+css+'''</style></head><body><div class="page narrow"><main>
<nav class="top"><a href="best5-daily-dashboard.html">일일 종목 스크리닝·보유</a><a href="best5-daily-dashboard.html#compare">전략 성과 비교</a><a href="best5-recommendation-manager.html">개인 매수 기록</a><a href="../index.html">보고서 목록</a></nav>
<span class="eyebrow">Best5 · Daily Trade Journal</span><h1>최근 6개월 매매 내역</h1><p class="dek">일일 스크리닝과 같은 검증 원장으로 갱신하는 ATR 4전략의 수락 거래입니다.</p>
<p id="asof"></p><div class="note"><b>보유 기록을 이어갑니다.</b> 최근 6개월은 조회 범위이며 계좌를 초기화하지 않습니다. 미청산 거래는 청산일·청산가를 비워 두고 기준일 종가로 평가합니다. 수량과 손익은 모의 백테스트 값이며 증권사 실제 체결 기록과는 별도입니다.</div>
<div id="metrics" class="metrics"></div>
<p class="small"><span class="trade-state exit-profit">익절</span> 손익 양수 · <span class="trade-state exit-loss">손절</span> 손익 음수 · <span class="trade-state exit-flat">본전·보유</span> · 청산 사유는 결과 옆에서 확인할 수 있습니다.</p><div class="tools"><input id="q" type="search" placeholder="티커·회사명 검색"><select id="strategy" aria-label="전략"><option value="">전체 전략</option></select><select id="status" aria-label="상태"><option value="">보유+청산</option><option value="보유">보유</option><option value="청산">청산</option></select><select id="result" aria-label="청산 결과"><option value="">전체 청산 결과</option><option value="익절">익절</option><option value="손절">손절</option><option value="본전">본전</option></select><label>시작 <input id="from" type="date"></label><label>끝 <input id="to" type="date"></label><select id="sort" aria-label="정렬"><option value="activity">최근 매매 순</option><option value="entry">최근 진입 순</option><option value="return">수익률 높은 순</option><option value="ticker">티커 순</option></select><button id="reset" type="button">필터 초기화</button><button id="download" type="button">표시 내역 CSV</button></div>
<p id="count"></p><div class="scroll"><table><thead><tr><th>전략</th><th>종목</th><th>신호일</th><th>진입일</th><th>청산일</th><th>상태</th><th>모의 수량</th><th>진입가</th><th>청산가</th><th>보유 평가가</th><th>수익률</th><th>손익($)</th><th>청산 결과 · 사유</th></tr></thead><tbody id="journal"></tbody></table></div>
<p class="small">선택한 기간에 진입·청산했거나 현재 보유 중인 거래를 표시합니다. 청산 결과는 비용 전 거래 손익이 양수면 익절, 음수면 손절, 0이면 본전으로 구분합니다. 목표 도달·채널 복귀·만기 등 청산 사유는 함께 표시합니다. 거래별 손익은 전체 보유기간 기준이며 계좌의 해당 기간 수익률과 다릅니다. 계좌 성과는 대시보드의 성과 비교를 확인하세요. 가격·손익은 달러 기준, 수수료·슬리피지·세금 미반영입니다.</p>
<footer>일일 스크리닝과 함께 갱신 · 같은 기준일과 원장 사용</footer></main></div><script id="payload" type="application/json">'''+data+r'''</script><script>
const D=JSON.parse(document.getElementById('payload').textContent),$=id=>document.getElementById(id),E=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),dt=x=>x?String(x).slice(0,10):'',N=x=>x==null?'–':Number(x).toFixed(2),P=x=>x==null?'–':`${Number(x)>=0?'+':''}${Number(x).toFixed(2)}%`,reason=x=>({stop:'손절가 도달',target:'목표 도달',horizon:'60거래일 만기',horizon_forced:'60거래일 만기',reversion:'채널 복귀',open:'보유'}[x]||x);
$('asof').textContent=`완료 데이터 기준일 ${D.as_of} · 조회 가능 ${D.six_month_start} ~ ${D.as_of} · 누적 운용 시작 ${D.fixed_start} · 원장 검증 통과`;
[...new Map(D.journal.map(x=>[x.strategy,x.strategy_label]))].forEach(([v,t])=>$('strategy').add(new Option(t,v)));
$('from').min=D.six_month_start;$('from').max=D.as_of;$('to').min=D.six_month_start;$('to').max=D.as_of;
let shown=[];
function stateBadge(x,full=true){const result=x.open_at_end?'보유':x.exit_result,kind=x.open_at_end?'holding':result==='익절'?'exit-profit':result==='손절'?'exit-loss':'exit-flat';return `<span class="trade-state ${kind}">${!x.open_at_end&&full?'청산 · ':''}${E(result)}</span>`}
function draw(){const begin=$('from').value,end=$('to').value,q=$('q').value.toLowerCase();shown=D.journal.filter(x=>(!$('strategy').value||x.strategy===$('strategy').value)&&(!$('status').value||x.state===$('status').value)&&(!$('result').value||x.exit_result===$('result').value)&&(`${x.ticker} ${x.name}`.toLowerCase().includes(q))&&((dt(x.entry_date)>=begin&&dt(x.entry_date)<=end)||(x.exit_date&&dt(x.exit_date)>=begin&&dt(x.exit_date)<=end)||(x.open_at_end&&dt(x.entry_date)<=end)));
 const key=x=>dt(x.exit_date)||dt(x.entry_date);shown.sort((a,b)=>$('sort').value==='ticker'?a.ticker.localeCompare(b.ticker)||key(b).localeCompare(key(a)):$('sort').value==='return'?b.return_pct-a.return_pct:$('sort').value==='entry'?dt(b.entry_date).localeCompare(dt(a.entry_date)):key(b).localeCompare(key(a)));
 $('journal').innerHTML=shown.map(x=>`<tr data-trade-id="${E(x.id)}"><td>${E(x.strategy_label)}</td><td><b>${E(x.ticker)}</b> ${E(x.name)}</td><td>${dt(x.event_date)}</td><td>${dt(x.entry_date)}</td><td>${dt(x.exit_date)||'–'}</td><td>${stateBadge(x)}</td><td>${x.quantity==null?'–':Number(x.quantity).toFixed(4)}</td><td>${N(x.entry_price)}</td><td>${N(x.exit_price)}</td><td>${x.open_at_end?N(x.valuation_price):'–'}</td><td class="${x.return_pct>=0?'pos':'neg'}">${P(x.return_pct)}</td><td class="${x.pnl>=0?'pos':'neg'}">${N(x.pnl)}</td><td>${x.open_at_end?'보유':`${stateBadge(x,false)} · ${E(reason(x.exit_reason))}`}</td></tr>`).join('')||'<tr><td colspan="13">해당 거래 없음</td></tr>';
 const closed=shown.filter(x=>!x.open_at_end),holds=shown.filter(x=>x.open_at_end),sum=a=>a.reduce((n,x)=>n+(x.pnl||0),0);$('metrics').innerHTML=[[shown.length,'표시 거래'],[holds.length,'현재 보유'],[closed.length,'청산 거래'],[N(sum(closed)),'표시 청산 거래 손익($)'],[N(sum(holds)),'보유 평가손익($)']].map(([v,t])=>`<div><b>${v}</b><span>${t}</span></div>`).join('');$('count').textContent=`전체 ${D.journal.length}건 중 ${shown.length}건 · ${begin} ~ ${end}`;
}
function reset(){$('q').value='';$('strategy').value='';$('status').value='';$('result').value='';$('sort').value='activity';$('from').value=D.six_month_start;$('to').value=D.as_of;draw()}
for(const id of ['q','from','to'])$(id).oninput=draw;for(const id of ['strategy','status','result','sort'])$(id).onchange=draw;$('reset').onclick=reset;reset();
$('download').onclick=()=>{const cols=['id','strategy','ticker','name','event_date','entry_date','exit_date','state','quantity','entry_price','exit_price','valuation_price','return_pct','pnl','exit_result','exit_reason'],cell=x=>'"'+String(x??'').replaceAll('"','""')+'"',csv=String.fromCharCode(65279)+[cols.join(','),...shown.map(x=>cols.map(c=>cell(x[c])).join(','))].join(String.fromCharCode(13,10)),u=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download=`best5-daily-trades-${D.as_of}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
</script></body></html>'''


def main():
    snapshot=load_snapshot()
    atomic_text(OUT,render(snapshot))
    atomic_text(ROOT/'results/best5_daily_trades_validation.json',json.dumps(dict(
        as_of=snapshot['as_of'],records=len(snapshot['journal']),source=SOURCE.name,status='PASS'),ensure_ascii=False,indent=2))
    print(f"journal asof={snapshot['as_of']} records={len(snapshot['journal'])} path={OUT}",flush=True)


if __name__=='__main__':main()
