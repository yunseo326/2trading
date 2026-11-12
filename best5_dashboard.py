"""A fixed-origin daily dashboard and trade history built from the shared backtest engine."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
import best5_runtime as rt
from compare_best5_reset import build_comparison
from report_design import CSS,FONTS,TRADE_STATUS_CSS

REPORT=rt.ROOT/'reports/best5-daily-dashboard.html'
STATE=rt.RESULTS/'best5_runtime_state.json'


def atomic_text(path,text):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(text,encoding='utf-8');os.replace(temporary,path)


def export_rows(rows,path):
    pd.DataFrame(rows).to_csv(path,index=False,encoding='utf-8-sig')


def enrich(rows,universe,end):
    meta=universe.set_index('ticker').to_dict('index')
    out=[]
    for x in rows:
        x=dict(x);p=rt.price(x['ticker']).loc[:end];cur=float(p.iloc[-1].Close)
        x['name']=meta.get(x['ticker'],{}).get('name','')
        x['current']=cur
        # Result and trigger are distinct: a channel/maturity exit can win or lose.
        x['exit_result']=('보유' if x['open_at_end'] else
                          '익절' if x['pnl']>1e-8 else '손절' if x['pnl'] < -1e-8 else '본전')
        if x['open_at_end']:
            x['return_pct']=(cur/x['entry_price']-1)*100
        pos=p.index.get_loc(pd.Timestamp(x['event_date']))
        x['remaining_exit_bars']=max(0,60-(len(p)-1-pos))
        x['id']=rt.trade_id(x)
        out.append(x)
    return out


def select_pending(source,holds,end):
    out=[]
    for code,label,cap in rt.SPECS:
        active={x['ticker'] for x in holds if x['strategy']==code}
        free=max(0,cap-len(active))
        g=source[(source.strategy==code)&~source.ticker.isin(active)].copy()
        g=g.sort_values(['atr_score','ticker'],ascending=[False,True]).head(free)
        for _,x in g.iterrows():
            out.append(dict(x,strategy_label=label,current=float(rt.price(x.ticker).loc[end,'Close']),
                            entry_date='',entry_price=None,state='다음 시가 대기',available_slots=free))
    return out


def render(payload):
    data=json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('</','<\\/')
    css=CSS+TRADE_STATUS_CSS+'''
.tools,.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:18px 0}button,input,select{font:inherit;padding:9px 12px;border:1px solid var(--line);background:var(--surface);color:var(--ink);border-radius:7px}button{cursor:pointer}.tabs button.active{background:var(--ink);color:var(--surface)}.panel[hidden]{display:none}.scroll{overflow:auto}.page.narrow table{min-width:1000px}.badge{display:inline-block;padding:4px 9px;background:#e7efe9;color:#24543c;border-radius:12px;font-size:12px}.reason{font-size:12px}.note{margin:16px 0;padding:16px;border:1px solid var(--line);border-radius:8px}.pos{color:#1c7259}.neg{color:#b04a3d}.metric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:12px;margin:20px 0}.metric-grid>div{padding:16px;border:1px solid var(--line);border-radius:8px}.metric-grid b{display:block;font-size:23px}.metric-grid span{font-size:12px;color:var(--muted)}.chart{width:100%;height:200px}.small{font-size:12px;color:var(--muted)}.tools input[type=search]{min-width:230px}th,td{white-space:nowrap}td:nth-child(-n+3),th:nth-child(-n+3){text-align:left}
'''
    css+=' .tabs{position:sticky;top:0;z-index:10;background:var(--surface);padding:8px 0}.panel{scroll-margin-top:75px}'
    return '''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 일일 매매 대시보드</title>'''+FONTS+'<style>'+css+'''</style></head><body><div class="page narrow"><main>
<nav class="top"><a href="../index.html">보고서 목록</a><a href="best5-daily-trades.html">매매 내역 별도 보기</a><a href="best5-recommendation-manager.html">개인 매수 기록</a><a href="best5-journal-analysis.html">과거 전략 연구</a></nav>
<span class="eyebrow">Best5 · Shared Backtest & Daily</span><h1>Best5 일일 매매 대시보드</h1>
<p class="dek">ATR 개선판 · 고정 시작일부터 포지션을 이어가는 일별 평가자산 백테스트와 동일한 매매 원장입니다.</p>
<div class="badge">누적 운용 · 6개월은 조회 범위</div><p id="asof"></p><div id="metrics" class="metric-grid"></div>
<div class="note"><b>이번 전환:</b> 매일 6개월 전으로 초기화하던 방식을 고정 시작일 누적 재생으로 변경했습니다. 데이터 종료는 매도가 아니며 미청산 포지션은 유지합니다. 실제 60거래일 만기는 종가 청산으로 기록합니다. 기존 청산손익 방식의 과거 성과표는 별도 연구 버전입니다.</div>
<div class="tabs"><button data-panel="daily" class="active">오늘 매매·현재 보유</button><button data-panel="history">최근 6개월 매매 내역</button><button data-panel="compare">초기화·전략 성과 비교</button><button data-panel="guide">어떻게 보면 되나요?</button></div>
<section id="daily" class="panel"><div id="changes"></div><h2>기준일 체결 <small id="buyCount"></small></h2><div id="buys"></div><h2>기준일 청산 <small id="sellCount"></small></h2><div id="sells"></div><h2>누적 운용 현재 보유 포지션 <small id="holdCount"></small></h2><div id="holds"></div><h2>다음 거래일 시가 대기 후보 <small id="pendingCount"></small></h2><p class="small">현재 보유 중복과 가용 슬롯을 반영한 후보입니다. 진입가와 목표가는 미확정이며 다음 시가·갭과 실제 청산 반영 후 최종 수락이 달라질 수 있습니다.</p><div id="pending"></div></section>
<section id="history" class="panel" hidden><h2>최근 6개월 매매 내역</h2><p>전략의 수락 거래 전체를 표시합니다. 증권사 주문 내역과 개인 체크 장부는 별도입니다. 보유 포지션의 청산일·청산가는 비워 둡니다.</p><p class="small"><span class="trade-state exit-profit">익절</span> 손익 양수 · <span class="trade-state exit-loss">손절</span> 손익 음수 · <span class="trade-state exit-flat">본전·보유</span> · 청산 사유는 결과 옆에서 확인할 수 있습니다.</p><div class="tools"><input id="q" type="search" placeholder="티커·회사명 검색"><select id="strategy"><option value="">전체 전략</option></select><select id="status"><option value="">보유+청산</option><option value="보유">보유</option><option value="청산">청산</option></select><select id="result" aria-label="청산 결과"><option value="">전체 청산 결과</option><option value="익절">익절</option><option value="손절">손절</option><option value="본전">본전</option></select><label>시작 <input id="from" type="date"></label><label>끝 <input id="to" type="date"></label><button id="download">표시 내역 CSV</button></div><p id="historyCount"></p><div id="journal"></div></section>
<section id="compare" class="panel" hidden><h2>현재 운용 전략과 비교 대상</h2><div class="note"><b>현재 스크리닝·매매 내역: ATR 개선판·4전략</b><br>4전략과 5전략은 운용 규칙의 개수입니다. 비교표를 보거나 기간을 바꿔도 운용 전략이 전환되지는 않습니다.</div><div class="scroll"><table><thead><tr><th>구분</th><th>전략 구성</th><th>같은 날 후보 선택</th></tr></thead><tbody><tr><td><b>ATR 개선판·4전략 · 현재 운용</b></td><td>S8·RMSE2·S3·S13</td><td>S8·S3: ATR% 높은 순. S13: 기존 돌파폭 순. RMSE2: 이탈폭과 거래량 순위 반영.</td></tr><tr><td>원본 규칙·공통 4전략 · 비교용</td><td>같은 4전략</td><td>S8·S3·S13: 기존 돌파폭 순. RMSE2: FIFO.</td></tr><tr><td>원본 Best5·5전략 · 비교용</td><td>원본 공통 4전략 + TKFIB</td><td>TKFIB는 RMSE2 신호 중 전환선&lt;기준선과 피보나치 0~23.6% 조건을 더한 별도 계좌.</td></tr></tbody></table></div><p class="small">ATR%는 14일 ATR/종가입니다. 이 비교에서 공통 전략의 신호·청산 규칙은 같고 선택 순위가 다릅니다. 각 전략은 동일 초기 자본으로 출발합니다. 원본은 현재 공통 엔진에 원본 선택 규칙을 적용한 비교이며 과거 보고서 숫자의 재현을 뜻하지 않습니다. ‘개선판’은 버전 이름으로, 모든 기간의 우위를 보장하지 않습니다.</p><h2>6개월 초기화와 누적 운용 비교</h2><p>같은 시세·신호·보유 한도·일별 평가 엔진을 사용합니다. ‘초기화’는 각 6개월 시작일에 현금으로 새 출발하고, ‘누적’은 과거 보유와 자금을 이어받은 계좌의 해당 6개월 성과입니다.</p><div class="tools"><select id="window"></select></div><div id="comparison"></div><h2>같은 고정 시작일의 전체 성과</h2><div id="fullComparison"></div><p id="method" class="small"></p><div class="note"><b>해석:</b> ATR 개선판은 S8·S3 후보를 ATR%순으로 선택하고, S13은 기존 기준을 유지합니다. 공통 4전략끼리 먼저 비교하면 TKFIB 제외 효과와 순위 변경 효과를 구분할 수 있습니다. 수익률과 함께 MDD·구간별 일관성을 보세요. 이 결과는 과거 성과표의 숫자를 가져온 것이 아니라 현재 공통 엔진으로 다시 계산한 값입니다.</div></section>
<section id="guide" class="panel" hidden><h2>이 페이지 사용 순서</h2><ol><li>완료 데이터 기준일과 ‘검증 통과’를 확인합니다.</li><li>‘기준일 체결·청산’에서 실제 규칙상 수락 거래를 확인합니다. 당일 매수 후 청산한 거래도 두 목록에 모두 표시합니다.</li><li>‘현재 보유’는 매일 초기화하지 않습니다. 후보에 없어진 사실만으로 매도하지 않습니다.</li><li>‘최근 6개월 매매 내역’에서 진입·청산 날짜, 가격, 수량, 손익과 청산 사유를 확인하고 CSV로 저장합니다.</li><li>‘성과 비교’에서 공통 4전략 기준 ATR·원본을 비교한 다음 원래 5전략 구성의 차이를 확인합니다.</li></ol><h2>종료일과 만기</h2><p><b>데이터 종료:</b> 그날 종가로 평가할 뿐 매도하지 않습니다. 다음 실행에서도 같은 포지션을 이어갑니다.</p><p><b>기간 만기:</b> 신호일 기준 60번째 거래일의 종가에 청산합니다. 이 종가 청산으로 생긴 자금은 그날 시가 매수에 쓰지 않습니다. 채널 복귀의 다음 시가 청산은 해당 시가에서 신규 진입 전에 반영합니다.</p><p><b>전략별 독립 계좌:</b> S8·S3·S13은 최대 10종목, RMSE2는 최대 5종목이며 같은 전략 안의 동일 티커 추가 매수는 하지 않습니다. 전략 간 같은 종목은 별개 포지션입니다.</p><p><b>평가 방식:</b> 진입일 시가 기준 평가자산으로 매수 규모를 정하고, 매일 종가 기준으로 보유 손익과 MDD를 계산합니다. 실제 체결가·수량은 개인 장부에서 관리하세요.</p><p><b>연속성 검증:</b> 이후 실행이 과거 수락 거래나 매수가·수량을 바꾸면 발행을 멈추고 변경 내역을 남깁니다. 시세 수정과 전략 변경도 자동으로 덮어쓰지 않습니다.</p><p><b>자동 갱신:</b> 이 HTML은 생성 결과입니다. 수정된 프로젝트의 daily_one_click.py를 실행하는 경로가 유지되어야 다음 갱신에도 같은 규칙이 적용됩니다.</p></section>
<footer>모의 백테스트 수락 거래 · 수수료·슬리피지·세금 미반영</footer></main></div><script id="payload" type="application/json">'''+data+r'''</script><script>
const D=JSON.parse(document.getElementById('payload').textContent),$=id=>document.getElementById(id),E=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),date=x=>x?String(x).slice(0,10):'–',N=x=>x==null?'–':Number(x).toFixed(2),P=x=>x==null?'–':`${Number(x)>=0?'+':''}${Number(x).toFixed(2)}%`,reason=x=>({stop:'손절가 도달',target:'목표 도달',horizon:'60거래일 만기',horizon_forced:'60거래일 만기',reversion:'채널 복귀',open:'보유'}[x]||x),T=(heads,rows)=>`<div class="scroll"><table><thead><tr>${heads.map(x=>`<th>${x}</th>`).join('')}</tr></thead><tbody>${rows.join('')||`<tr><td colspan="${heads.length}">해당 거래 없음</td></tr>`}</tbody></table></div>`,tr=c=>`<tr>${c.map(x=>`<td>${x}</td>`).join('')}</tr>`;
$('asof').textContent=`완료 데이터 기준일 ${D.as_of} · 누적 재생 시작 ${D.fixed_start} · 검증 통과 · ${D.universe_count}종목`;
const last=D.comparison.windows.filter(x=>x.end===D.as_of&&x.variant==='ATR 개선판·4전략')[0],m=last.continued;
$('metrics').innerHTML=[[D.holds.length,'현재 보유 포지션'],[D.pending.length,'다음 시가 대기'],[P(m.return_pct),'최근 6개월 누적 운용 수익률'],[P(m.mdd_pct),'최근 6개월 MDD'],[D.buys.length,'기준일 체결'],[D.sells.length,'기준일 청산']].map(([v,t])=>`<div><b>${v}</b><span>${t}</span></div>`).join('');
function stateBadge(x,full=true){const result=x.open_at_end?'보유':x.exit_result,kind=x.open_at_end?'holding':result==='익절'?'exit-profit':result==='손절'?'exit-loss':'exit-flat';return `<span class="trade-state ${kind}">${!x.open_at_end&&full?'청산 · ':''}${E(result)}</span>`}
function journal(rows){return T(['전략','종목','신호일','진입일','청산일','상태','수량','진입가','청산가 / 평가가','수익률','손익','청산 결과 · 사유'],rows.map(x=>tr([E(x.strategy_label),`<b>${E(x.ticker)}</b> ${E(x.name)}`,date(x.event_date),date(x.entry_date),date(x.exit_date),stateBadge(x),N(x.quantity),N(x.entry_price),N(x.open_at_end?x.current:x.exit_price),P(x.return_pct),N(x.pnl),x.open_at_end?'보유':`${stateBadge(x,false)} · ${E(reason(x.exit_reason))}`])))}
$('buys').innerHTML=journal(D.buys);$('sells').innerHTML=journal(D.sells);
$('holds').innerHTML=T(['전략','종목','진입일','진입 대비 수익률','진입가','현재가','손절가 (현재 대비)','목표가 (진입 대비)','목표 도달률','최대 청산까지'],D.holds.map(x=>{const st=x.stop==null?null:(x.stop/x.current-1)*100,tg=x.target==null?null:(x.target/x.entry_price-1)*100,progress=x.target==null||x.target===x.entry_price?null:(x.current-x.entry_price)/(x.target-x.entry_price)*100;return tr([E(x.strategy_label),`<b>${E(x.ticker)}</b> ${E(x.name)}`,date(x.entry_date),P(x.return_pct),N(x.entry_price),N(x.current),`${N(x.stop)} (${P(st)})`,`${N(x.target)} (${P(tg)})`,P(progress),`${x.remaining_exit_bars}거래일`])}));
$('pending').innerHTML=T(['전략','종목','신호일','현재가','손절 참고','진입가','목표가','상태'],D.pending.map(x=>tr([E(x.strategy_label),E(x.ticker),date(x.event_date),N(x.current),N(x.stop),'미확정','미확정',E(x.state)])));
const holdTable=$('holds').querySelector('table'),holdRows=[...holdTable.tBodies[0].rows].map((el,i)=>({el,x:D.holds[i]})).filter(r=>r.x),order=['S8','RMSE2','S3','S13'];
for(const [col,label,value,initial] of [[2,'진입일',x=>String(x.entry_date),-1],[8,'목표 도달률',x=>x.target==null||x.target===x.entry_price?null:(x.current-x.entry_price)/(x.target-x.entry_price),-1],[9,'최대 청산까지',x=>x.remaining_exit_bars,1]]){const th=holdTable.tHead.rows[0].cells[col];th.innerHTML=`<button type="button">${label} ↕</button>`;let direction=initial;th.querySelector('button').onclick=()=>{const cmp=(a,b)=>{const av=value(a.x),bv=value(b.x);if(av==null)return bv==null?0:1;if(bv==null)return -1;return direction*(typeof av==='string'?av.localeCompare(bv):av-bv)};for(const code of order)holdRows.filter(r=>r.x.strategy===code).sort(cmp).forEach(r=>holdTable.tBodies[0].appendChild(r.el));direction*=-1}}
for(const [id,key] of [['buyCount','buys'],['sellCount','sells'],['holdCount','holds'],['pendingCount','pending']])$(id).textContent=`${D[key].length}건`;
$('changes').innerHTML=`<p class="small">원장 검증: ${D.validation.trade_count}건 수락 거래 · 평가자산 대조 오차 ${N(D.validation.nav_error)} · ${D.validation.continuity}</p>`;
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!==b.dataset.panel);document.querySelectorAll('.tabs button').forEach(t=>t.classList.toggle('active',t===b));location.hash=b.dataset.panel});
if(location.hash){const b=document.querySelector(`.tabs button[data-panel="${location.hash.slice(1)}"]`);if(b)b.click()}
$('from').value=D.six_month_start;$('to').value=D.as_of;$('from').min=D.six_month_start;$('to').max=D.as_of;
[...new Map(D.journal.map(x=>[x.strategy,x.strategy_label]))].forEach(([v,t])=>$('strategy').add(new Option(t,v)));
let shown=[];function draw(){const begin=$('from').value,end=$('to').value,q=$('q').value.toLowerCase();shown=D.journal.filter(x=>(!$('strategy').value||x.strategy===$('strategy').value)&&(!$('status').value||x.state===$('status').value)&&(!$('result').value||x.exit_result===$('result').value)&&(`${x.ticker} ${x.name}`.toLowerCase().includes(q))&&((date(x.entry_date)>=begin&&date(x.entry_date)<=end)||(x.exit_date&&date(x.exit_date)>=begin&&date(x.exit_date)<=end)||(x.open_at_end&&date(x.entry_date)<=end))).sort((a,b)=>String(b.entry_date).localeCompare(String(a.entry_date)));$('journal').innerHTML=journal(shown);$('historyCount').textContent=`${shown.length}건 · 해당 기간 진입·청산 또는 현재 보유 거래`}
for(const id of ['q','from','to'])$(id).oninput=draw;for(const id of ['strategy','status','result'])$(id).onchange=draw;draw();
$('download').onclick=()=>{const cols=['strategy','ticker','event_date','entry_date','exit_date','state','quantity','entry_price','exit_price','valuation_price','return_pct','pnl','exit_result','exit_reason'],cell=x=>'"'+String(x??'').replaceAll('"','""')+'"',csv='\ufeff'+[cols.join(','),...shown.map(x=>cols.map(c=>cell(x[c])).join(','))].join('\r\n'),u=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download=`best5-trades-${D.as_of}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
const periods=[...new Set(D.comparison.windows.map(x=>`${x.start} ~ ${x.end}`))].reverse();periods.forEach(x=>$('window').add(new Option(x,x)));
function comp(){const w=D.comparison.windows.filter(x=>`${x.start} ~ ${x.end}`===$('window').value);$('comparison').innerHTML=T(['전략 구성','누적 운용 수익률','초기화 수익률','누적 MDD','초기화 MDD','누적 신규 거래','초기화 신규 거래','서로 다른 수락 거래'],w.map(x=>tr([E(x.variant),P(x.continued.return_pct),P(x.cold_start.return_pct),P(x.continued.mdd_pct),P(x.cold_start.mdd_pct),x.continued.trades,x.cold_start.trades,`${x.only_continued} / ${x.only_cold}`])))}$('window').onchange=comp;comp();
$('fullComparison').innerHTML=T(['전략 구성','누적 수익률','MDD','수락 거래','청산 승률'],D.comparison.full.map(x=>tr([E(x.variant),P(x.return_pct),P(x.mdd_pct),x.trades,P(x.win_rate_pct)])));$('method').textContent=D.comparison.interpretation;
</script></body></html>'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--accept-history-revision',action='store_true',help='검토한 원장 변경을 새 기준으로 채택')
    args=parser.parse_args()
    u,q,end,channel,events=rt.local_context()
    data,pending_source,digest=rt.build_candidates(u,end,channel,events)
    comparison,variants=build_comparison(data,end,digest)
    accepted,nav,summaries,*_=variants['ATR 개선판·4전략']
    accepted=enrich(accepted,u,end)
    holds=[x for x in accepted if x['open_at_end']]
    prior=json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else None
    changes=[]
    if prior:
        if end<pd.Timestamp(prior['as_of']):raise SystemExit('발행 중단: 완료 데이터 기준일이 이전 운용 기준일보다 과거입니다.')
        if prior['engine_fingerprint']!=rt.engine_fingerprint():
            changes.append(dict(reason='엔진 또는 전략 설정 변경'))
        changes+=rt.check_continuity(prior['journal'],accepted,prior['as_of'])
        old_equity=rt.RESULTS/'best5_daily_equity.csv'
        if old_equity.exists():
            old_nav=pd.read_csv(old_equity,index_col=0,parse_dates=True)['nav']
            old_nav=old_nav[old_nav.index<=pd.Timestamp(prior['as_of'])]
            new_nav=nav.nav.reindex(old_nav.index)
            mismatched=~np.isclose(old_nav.to_numpy(),new_nav.to_numpy(),rtol=1e-9,atol=1e-5)
            changes.extend(dict(date=str(dt.date()),reason='과거 일별 평가자산 변경') for dt in old_nav.index[mismatched])
    if changes:
        atomic_text(rt.RESULTS/'best5_history_revision.json',json.dumps(changes,ensure_ascii=False,indent=2))
        if not args.accept_history_revision:
            raise SystemExit(f'발행 중단: 과거 원장 변경 {len(changes)}건. results/best5_history_revision.json 확인 필요.')
    final_nav=float(nav.nav.iloc[-1]);pnl=sum(x['pnl'] for x in accepted)
    error=abs(final_nav-400000.-pnl)
    if error>1e-5:raise ValueError(f'NAV/거래 손익 불일치: {error}')
    if len({rt.trade_id(x) for x in accepted})!=len(accepted):raise ValueError('수락 거래 중복')
    for code,_,cap in rt.SPECS:
        owned=[x['ticker'] for x in holds if x['strategy']==code]
        if len(owned)>cap or len(set(owned))!=len(owned):raise ValueError(f'{code}: 보유 한도/중복 위반')
    endstr=str(end.date());six=end-pd.DateOffset(months=6)
    buys=[x for x in accepted if pd.Timestamp(x['entry_date'])==end]
    sells=[x for x in accepted if not x['open_at_end'] and pd.Timestamp(x['exit_date'])==end]
    pending=select_pending(pending_source,holds,end)
    validation=dict(trade_count=len(accepted),nav_error=error,
                    continuity='최초 전환 기준 저장' if prior is None else ('검토된 변경 채택' if changes else '과거 수락 거래 일치'))
    public_journal=[x for x in accepted if x['open_at_end'] or pd.Timestamp(x['entry_date'])>=six or
                    (not x['open_at_end'] and pd.Timestamp(x['exit_date'])>=six)]
    payload=dict(as_of=endstr,fixed_start=rt.config()['replay_start'],six_month_start=str(six.date()),
                 universe_count=len(u),journal=rt.safe_records(public_journal),holds=rt.safe_records(holds),
                 buys=rt.safe_records(buys),sells=rt.safe_records(sells),pending=rt.safe_records(pending),
                 comparison=comparison,validation=validation)
    html=render(payload)
    export_rows(holds,rt.RESULTS/'best5_daily_holdings.csv')
    export_rows([dict(x,action='기준일 체결') for x in buys]+[dict(x,action='기준일 청산') for x in sells]+
                [dict(x,action='다음 거래일 시가 대기') for x in pending],rt.RESULTS/'best5_daily_actions.csv')
    export_rows(accepted,rt.RESULTS/'best5_daily_trade_journal.csv')
    nav.to_csv(rt.RESULTS/'best5_daily_equity.csv',encoding='utf-8-sig')
    atomic_text(REPORT,html)
    atomic_text(rt.RESULTS/'best5_dashboard_validation.json',json.dumps(dict(validation,as_of=endstr),ensure_ascii=False,indent=2))
    atomic_text(STATE,json.dumps(dict(as_of=endstr,engine_fingerprint=rt.engine_fingerprint(),
                                     journal=rt.safe_records(accepted)),ensure_ascii=False))
    print(f'asof={endstr} holds={len(holds)} buys={len(buys)} sells={len(sells)} history={len(accepted)} NAV error={error:.8f}',flush=True)


if __name__=='__main__':main()
