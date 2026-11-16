"""최대 CAGR Best5 최근 7일 추천과 브라우저 로컬 보유관리 페이지."""
from __future__ import annotations
import json
from datetime import date,timedelta
from pathlib import Path
import numpy as np
import pandas as pd
import backtest_top5_channel_combinations as top5
from universe import load_daily_usable_universe
from report_design import CSS, FONTS, TRADE_STATUS_CSS

ROOT=Path(__file__).parent;R=ROOT/"results";CACHE=ROOT/"cache"/"prices";OUT=ROOT/"reports"/"best5_recommendation_manager.html"
TODAY=date.today();CUTOFF=pd.Timestamp(TODAY-timedelta(days=7))
def price(t):
 p=CACHE/f"{t}_1d_10y.parquet"
 if not p.exists():return None
 d=pd.read_parquet(p).sort_index();d.index=pd.to_datetime(d.index).tz_localize(None);return d.rename(columns=lambda c:str(c).title())
def entry_terms(d,i,stop,rr):
 """다음 봉이 없으면 신호일 종가를 미확정 진입가로 대입하지 않는다."""
 if i+1>=len(d):return None,"","다음 거래일 시가 대기",None
 entry=float(d.iloc[i+1].Open)
 if not np.isfinite(entry) or entry<=stop:return None,None,None,None
 return entry,str(d.index[i+1].date()),"진입가 확정",entry+rr*(entry-stop)
def top_rows(meta):
 out=[]; specs={"S8":(10,4,"S8 변동성 돌파"),"S3":(10,3,"S3 Darvas Box"),"S13":(10,2,"S13 NR7")}
 for t,info in meta.items():
  d=price(t)
  if d is None or len(d)<80:continue
  s=top5.signals(d);o,h,l,c=(d[x].astype(float) for x in("Open","High","Low","Close"));atr=s.atr
  # 검증된 새 선택규칙: S8·S3는 같은 날 후보를 ATR%(ATR/종가) 내림차순으로
  # 배정한다. S13은 하위기간 성과가 나빠져 기존 돌파폭 점수를 유지한다.
  atr_pct=atr/c*100
  scores={"S8":atr_pct,"S3":atr_pct,"S13":(c/h.shift(1)-1)*100}
  for code,(cap,rr,label) in specs.items():
   for i in np.flatnonzero(s[code].to_numpy(bool)&(d.index>=CUTOFF)):
    close=float(d.iloc[i].Close);stop=close-max(2.5*float(atr.iloc[i]),.025*close)
    if code=="S3":stop=min(stop,float(s.iloc[i].s3_box_bottom))
    if not np.isfinite(stop):continue
    entry,ed,state,target=entry_terms(d,i,stop,rr)
    if state is None:continue
    out.append(dict(strategy=code,strategy_label=label,ticker=t,name=info.get("name",""),sector=info.get("sector",""),signal_date=str(d.index[i].date()),entry_date=ed,entry_ref=entry,current=float(d.iloc[-1].Close),stop=stop,target=target,strength=float(scores[code].iloc[i]),selection="natural_strength",cap=cap,state=state,rule=f"ATR 손절 · RR 1:{rr}"))
 return out
def channel_rows(meta):
 # TKFIB(전환선·기준선+피보나치)는 2026-09-01 78개 전략 카탈로그 사후평가에서
 # 제외했다(results/best5-catalog-analysis.html) — 2023~2026 클린 표본에서
 # RMSE2 기준선보다 CAGR 11.2%p 낮았다. RMSE2만 남긴다.
 source=R/"channel_daily_backtest_below.csv"
 if not source.exists():source=R/"channel_backtest_below.csv"
 d=pd.read_csv(source,parse_dates=["event_date","entry_date","exit_date"]);d=d[(d.channel=="rmse")&(d.mult==2)&(d.event_date>=CUTOFF)].copy()
 d=d[d.ticker.isin(set(meta))]
 out=[]
 for x in d.itertuples():
  p=price(x.ticker);cur=float(p.iloc[-1].Close) if p is not None else float(x.exit_price);info=meta.get(x.ticker,{})
  out.append(dict(strategy="RMSE2",strategy_label="RMSE×2 하단 기준선",ticker=x.ticker,name=info.get("name",""),sector=info.get("sector",""),signal_date=str(x.event_date.date()),entry_date=str(x.entry_date.date()),entry_ref=float(x.entry_price),current=cur,stop=None,target=None,strength=abs(float(x.dev_pct)),selection="fifo",cap=5,state="진입가 확정",rule="고정손절 없음 · 채널복귀/60봉"))
 return out
def select(rows):
 d=pd.DataFrame(rows);out=[]
 for _,g in d.groupby(["strategy","signal_date"]):
  cap=int(g.cap.iloc[0]);g=g.sort_values(["strength","ticker"],ascending=[False,True]) if g.selection.iloc[0]=="natural_strength" else g.sort_values(["entry_date","ticker"])
  chosen=g.head(cap).copy();chosen["selection_rank"]=range(1,len(chosen)+1);chosen["selection_label"]=np.where(chosen.selection.eq("natural_strength"),"자연강도 순","FIFO")
  out+=chosen.to_dict("records")
 return sorted(out,key=lambda x:(x["signal_date"],x["strategy"],x["ticker"]),reverse=True)
def main():
 global TODAY,CUTOFF
 from best5_runtime import LABELS
 state_path=R/'best5_runtime_state.json'
 if not state_path.exists():raise SystemExit('먼저 build_daily_best5_dashboard.py를 실행해 공통 원장을 생성하세요.')
 state=json.loads(state_path.read_text(encoding='utf-8'));asof=pd.Timestamp(state['as_of']);cutoff=asof-pd.Timedelta(days=7)
 TODAY=asof.date();CUTOFF=cutoff
 payload=(ROOT/'reports/best5-daily-dashboard.html').read_text(encoding='utf-8')
 import re
 dashboard=json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',payload,re.S).group(1))
 recs=[]
 for x in state['journal']:
  if pd.Timestamp(x['event_date'])<cutoff:continue
  recs.append(dict(strategy=x['strategy'],strategy_label=x['strategy_label'],ticker=x['ticker'],name=x.get('name',''),
   sector='',signal_date=str(x['event_date'])[:10],entry_date=str(x['entry_date'])[:10],entry_ref=x['entry_price'],
   current=x['current'],stop=x.get('stop'),target=x.get('target'),strength=x.get('strength') or 0,
   selection='natural_strength',cap=5 if x['strategy']=='RMSE2' else 10,state='백테스트 수락 · '+x['state'],
   rule='공통 백테스트 원장',exit_result=x.get('exit_result'),open_at_end=x['open_at_end']))
 for x in dashboard['pending']:
  recs.append(dict(strategy=x['strategy'],strategy_label=x['strategy_label'],ticker=x['ticker'],name='',sector='',
   signal_date=str(x['event_date'])[:10],entry_date='',entry_ref=None,current=x['current'],stop=x.get('stop'),target=None,
   strength=x.get('atr_score') or 0,selection='natural_strength',cap=x['available_slots'],state='다음 거래일 시가 대기',rule='공통 엔진 가용 슬롯'))
 ranks={}
 for x in recs:
  k=(x['strategy'],x['signal_date']);ranks[k]=ranks.get(k,0)+1
  x['selection_rank']=ranks[k];x['selection_label']='공통 엔진 수락' if x['entry_ref'] is not None else '가용 슬롯 후보'
 latest=state['as_of'];data=json.dumps(recs,ensure_ascii=False,separators=(',',':'),allow_nan=False)
 page_css = """
.tools,.stats{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}
input,select,button{font:inherit;border:1px solid var(--line);border-radius:7px;padding:7px;background:var(--surface);color:var(--ink)}
input[type=search]{min-width:240px}
.stat{background:var(--surface);border:1px solid var(--line);border-radius:9px;padding:10px 14px}
.scroll table{min-width:1180px;font-size:12px}
.scroll th:nth-child(-n+5),.scroll td:nth-child(-n+5){text-align:left}
.buy{background:color-mix(in srgb, var(--pos) 12%, var(--surface))}
.skip{background:color-mix(in srgb, var(--neg) 10%, var(--surface))}
.pos{color:var(--pos)}
.neg{color:var(--neg)}
.small{width:88px}
.memo{width:190px}
.danger{color:#fff;background:var(--neg)}
"""
 t = (r'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 최근 7일 추천·보유 관리</title>'''
      + FONTS + '<style>' + CSS + TRADE_STATUS_CSS + page_css + r'''</style></head><body><div class="page narrow"><main>
<nav class="top"><a href="current-best5-dashboard.html">최대 CAGR Best5</a><a href="fair-strategy-ranking.html">전체 순위</a></nav>
<span class="eyebrow">Best5 · Recommendation Manager</span>
<h1>Best5 최근 7일 추천·보유 관리</h1>
<p class="dek">오늘 __TODAY__ 기준 · 추천 구간 __CUTOFF__~__TODAY__ · 신호 최신일 __LATEST__</p>
<div class="note"><b>브라우저 로컬 장부:</b> 체크하면 매수로 간주해 이 브라우저에만 저장합니다. 서버로 전송되지 않습니다. ‘보유종목이 더 좋아 미매수’ 같은 사유는 결정란과 메모에 기록하세요.</div><div class="stats"><div class="stat">추천 <b id="nRec"></b></div><div class="stat">매수/보유 <b id="nHold"></b></div><div class="stat">미매수 <b id="nSkip"></b></div><div class="stat">평가손익 <b id="pnl"></b></div></div><h2>최근 7일 추천</h2><div class="tools"><input id="q" type="search" placeholder="티커·종목·전략 검색"><select id="st"><option value="">전체 전략</option></select><select id="dc"><option value="">전체 결정</option><option value="bought">매수</option><option value="better_holding">보유종목이 더 좋아 미매수</option><option value="watch">관망</option><option value="reject">제외</option></select><button id="ex">JSON 내보내기</button><button id="im">JSON 가져오기</button><input id="file" type="file" accept="application/json" hidden></div><div class="scroll"><table><thead><tr><th>매수</th><th>결정</th><th>신호일</th><th>전략</th><th>종목</th><th>상태</th><th>진입참고</th><th>현재</th><th>손절</th><th>목표/청산</th><th>강도</th><th>메모</th></tr></thead><tbody id="rb"></tbody></table></div><h2>체크한 종목 관리</h2><div class="scroll"><table><thead><tr><th>종목</th><th>전략</th><th>매수일</th><th>수량</th><th>매수가</th><th>현재가</th><th>손절</th><th>목표</th><th>상태</th><th>매도가</th><th>손익</th><th>메모</th><th>삭제</th></tr></thead><tbody id="hb"></tbody></table></div><button id="clear" class="danger">이 브라우저 장부 전체 삭제</button></main></div><script>const R=__DATA__,K='best5_portfolio_v1';let B=JSON.parse(localStorage.getItem(K)||'{}');const ID=r=>`${r.strategy}|${r.ticker}|${r.signal_date}`,E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])),M=x=>x==null?'–':Number(x).toFixed(2);function get(r){return B[ID(r)]||(B[ID(r)]={decision:'',memo:'',qty:1,buyPrice:r.entry_ref,buyDate:r.entry_date||r.signal_date,status:'holding',sellPrice:null})}function save(){localStorage.setItem(K,JSON.stringify(B));render()}function rec(){let z=q.value.toLowerCase();rb.innerHTML='';R.filter(r=>(!st.value||r.strategy===st.value)&&(`${r.ticker} ${r.name} ${r.strategy_label}`.toLowerCase().includes(z))&&(!dc.value||(B[ID(r)]?.decision||'')===dc.value)).forEach(r=>{let b=B[ID(r)]||{},tr=document.createElement('tr');tr.className=b.decision==='bought'?'buy':(b.decision&&b.decision!=='watch'?'skip':'');tr.innerHTML=`<td><input type=checkbox ${b.decision==='bought'?'checked':''}></td><td><select><option value="">미정</option><option value=bought>매수</option><option value=better_holding>보유종목이 더 좋아 미매수</option><option value=watch>관망</option><option value=reject>제외</option></select></td><td>${r.signal_date}</td><td>${E(r.strategy_label)}</td><td><b>${r.ticker}</b> ${E(r.name)}</td><td>${r.state}</td><td>${M(r.entry_ref)}</td><td>${M(r.current)}</td><td>${M(r.stop)}</td><td>${r.target==null?'채널복귀/60봉':M(r.target)}</td><td>${r.strength.toFixed(2)}</td><td><input class=memo value="${E(b.memo||'')}"></td>`;let ck=tr.querySelector('input'),s=tr.querySelector('select'),mm=tr.querySelector('.memo');s.value=b.decision||'';ck.onchange=()=>{get(r).decision=ck.checked?'bought':'';save()};s.onchange=()=>{get(r).decision=s.value;save()};mm.onchange=()=>{get(r).memo=mm.value;save()};rb.append(tr)})}function set(k,f,v){B[k][f]=v;save()}function holds(){hb.innerHTML='';let total=0,cost=0,n=0;R.forEach(r=>{let k=ID(r),b=B[k];if(!b||b.decision!=='bought')return;n++;let px=b.status==='sold'&&b.sellPrice?+b.sellPrice:r.current,p=(px-(+b.buyPrice||0))*(+b.qty||0);total+=p;cost+=(+b.buyPrice||0)*(+b.qty||0);let tr=document.createElement('tr');tr.innerHTML=`<td><b>${r.ticker}</b></td><td>${E(r.strategy_label)}</td><td><input type=date value="${b.buyDate||''}"></td><td><input class=small type=number step=any value="${b.qty}"></td><td><input class=small type=number step=any value="${b.buyPrice}"></td><td>${M(r.current)}</td><td>${M(r.stop)}</td><td>${r.target==null?'채널복귀':M(r.target)}</td><td><select><option value=holding>보유</option><option value=sold>매도완료</option></select></td><td><input class=small type=number step=any value="${b.sellPrice??''}"></td><td class="${p>=0?'pos':'neg'}">${p.toFixed(2)}</td><td><input class=memo value="${E(b.memo||'')}"></td><td><button>삭제</button></td>`;let i=tr.querySelectorAll('input'),s=tr.querySelector('select');s.value=b.status;i[0].onchange=e=>set(k,'buyDate',e.target.value);i[1].onchange=e=>set(k,'qty',+e.target.value);i[2].onchange=e=>set(k,'buyPrice',+e.target.value);s.onchange=e=>set(k,'status',e.target.value);i[3].onchange=e=>set(k,'sellPrice',e.target.value===''?null:+e.target.value);i[4].onchange=e=>set(k,'memo',e.target.value);tr.querySelector('button').onclick=()=>{if(confirm('기록을 삭제할까요?')){delete B[k];save()}};hb.append(tr)});nHold.textContent=n;nSkip.textContent=Object.values(B).filter(x=>x.decision&&x.decision!=='bought'&&x.decision!=='watch').length;pnl.textContent=`${total>=0?'+':''}${total.toFixed(2)} (${cost?(total/cost*100).toFixed(2):'0.00'}%)`}function render(){rec();holds();nRec.textContent=R.length}[...new Map(R.map(r=>[r.strategy,r.strategy_label]))].forEach(([v,t])=>st.add(new Option(t,v)));q.oninput=rec;st.onchange=rec;dc.onchange=rec;ex.onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({exported:new Date().toISOString(),book:B},null,2)],{type:'application/json'}));a.download='best5-portfolio.json';a.click()};im.onclick=()=>file.click();file.onchange=async e=>{let x=JSON.parse(await e.target.files[0].text());B=x.book||x;save()};clear.onclick=()=>{if(confirm('전체 장부를 삭제할까요?')){B={};save()}};render();</script></body></html>''')
 t=t.replace('체크하면 매수로 간주해 이 브라우저에만 저장합니다. 서버로 전송되지 않습니다.', '체크하면 매수로 간주합니다. 현재 GitHub Pages 버전은 이 브라우저에 저장하며 JSON 백업·복원이 가능합니다. 다음 거래일 시가 대기 종목은 진입가와 목표가가 미확정이며, 실제 체결 후 매수가를 입력해야 합니다. 서버 동기화는 승인된 후속 확장 항목입니다.')
 t=t.replace('<nav class="top"><a href="current-best5-dashboard.html">', '<nav class="top"><a href="best5-trade-journal.html">실제 체결 매매일지·6개월 보유</a><a href="current-best5-dashboard.html">')
 t=t.replace('<select id="dc">', '<select id="sel"><option value="">전체 선택기준</option><option value="natural_strength">자연강도</option><option value="fifo">FIFO</option></select><select id="dc">')
 t=t.replace('<select id="sel">', '<select id="sort"><option value="strength">자연강도/이탈폭 높은 순</option><option value="date_strength">최신일→강도 순</option><option value="ticker">티커 순</option><option value="strategy">전략→강도 순</option></select><select id="grp"><option value="mixed">전략·종목 섞어 보기</option><option value="ticker">같은 종목끼리 묶기</option><option value="strategy">같은 전략끼리 묶기</option></select><select id="sel">')
 t=t.replace("M=x=>x==null?'–':Number(x).toFixed(2)", "M=x=>x==null||!Number.isFinite(+x)?'–':Number(x).toFixed(2)")
 t=t.replace("buyDate:r.entry_date||r.signal_date", "buyDate:r.entry_date||''")
 t=t.replace('${b.buyPrice}', "${b.buyPrice??''}")
 t=t.replace("r.target==null?'채널복귀/60봉':M(r.target)", "r.target==null?(r.state==='다음 거래일 시가 대기'?'미확정':'채널복귀/60봉'):M(r.target)")
 t=t.replace("r.target==null?'채널복귀':M(r.target)", "r.target==null?(r.strategy==='RMSE2'?'채널복귀':'미확정'):M(r.target)")
 t=t.replace('<div class="stats">', '<p class="note"><b>ATR 기반 선택기준:</b> S8·S3는 같은 날 신호 중 ATR%(14일 ATR/종가)가 높은 순으로 최대 10개를 선택합니다. S13은 검증 결과 기존 전일 고가 대비 상승폭을 유지합니다. RMSE×2 하단과 전환선·기준선+피보나치는 FIFO·5개를 유지합니다.</p><div class="stats">')
 t=t.replace('<th>상태</th><th>진입참고</th>', '<th>선택기준</th><th>선택순위</th><th>상태</th><th>진입참고</th>')
 t=t.replace('<th>강도</th><th>메모</th>', '<th>선택점수(ATR%/이탈폭)</th><th>메모</th>')
 t=t.replace("R.filter(r=>(!st.value||r.strategy===st.value)&&", "R.filter(r=>(!st.value||r.strategy===st.value)&&(!sel.value||r.selection===sel.value)&&")
 t=t.replace("rb.innerHTML='';R.filter", "rb.innerHTML='';let list=R.filter")
 t=t.replace("&&(!dc.value||(B[ID(r)]?.decision||'')===dc.value)).forEach(r=>{let b=", "&&(!dc.value||(B[ID(r)]?.decision||'')===dc.value));const cmp=(a,b)=>sort.value==='date_strength'?(b.signal_date.localeCompare(a.signal_date)||(b.strength-a.strength)):sort.value==='ticker'?a.ticker.localeCompare(b.ticker):sort.value==='strategy'?(a.strategy_label.localeCompare(b.strategy_label)||(b.strength-a.strength)):(b.strength-a.strength||b.signal_date.localeCompare(a.signal_date));if(grp.value==='ticker')list.sort((a,b)=>a.ticker.localeCompare(b.ticker)||cmp(a,b));else if(grp.value==='strategy')list.sort((a,b)=>a.strategy_label.localeCompare(b.strategy_label)||cmp(a,b));else list.sort(cmp);let last='';list.forEach(r=>{let group=grp.value==='ticker'?r.ticker:grp.value==='strategy'?r.strategy_label:'';if(group&&group!==last){let gh=document.createElement('tr');gh.innerHTML=`<td colspan=14 style=\"text-align:left;background:var(--warn-bg);font-weight:700\">${E(group)}${grp.value==='ticker'?' · '+E(r.name):''}</td>`;rb.append(gh);last=group}let b=")
 t=t.replace('<td>${r.state}</td><td>${M(r.entry_ref)}</td>', '<td><b>${r.selection_label}</b></td><td>${r.selection_rank}</td><td>${r.state}</td><td>${M(r.entry_ref)}</td>')
 t=t.replace('st.onchange=rec;dc.onchange=rec;', 'st.onchange=rec;sort.onchange=rec;grp.onchange=rec;sel.onchange=rec;dc.onchange=rec;')
 t=t.replace('RMSE×2 하단과 전환선·기준선+피보나치는 FIFO·5개를 유지합니다.', 'RMSE×2는 이탈강도와 동일일 거래량 순위를 사용합니다. 목록은 누적 운용 공통 엔진이 수락한 거래와 가용 슬롯 대기 후보이며, TKFIB는 운용에서 제외했습니다.')
 t=t.replace('<nav class="top">','<nav class="top"><a href="best5-daily-dashboard.html">공통 백테스트·6개월 매매 내역</a>')
 t=t.replace("function get(r){return B[ID(r)]||(B[ID(r)]={", "function get(r){return B[ID(r)]||(B[ID(r)]={record:r,")
 t=t.replace("function save(){localStorage", "R.forEach(r=>{if(B[ID(r)])B[ID(r)].record=r});function save(){localStorage")
 t=t.replace("R.forEach(r=>{let k=ID(r),b=B[k];if(!b||b.decision!=='bought')return;", "Object.entries(B).forEach(([k,b])=>{const parts=k.split('|'),r=R.find(x=>ID(x)===k)||{...(b.record||{strategy:parts[0],ticker:parts[1],signal_date:parts[2],strategy_label:parts[0]}),current:null,stop:null,target:null};if(!b||b.decision!=='bought')return;")
 t=t.replace("let px=b.status==='sold'&&b.sellPrice?+b.sellPrice:r.current,p=(px-(+b.buyPrice||0))*(+b.qty||0);total+=p;cost+=(+b.buyPrice||0)*(+b.qty||0);", "let px=b.status==='sold'&&b.sellPrice!=null?+b.sellPrice:r.current,p=px==null||b.buyPrice==null?null:(+px-(+b.buyPrice))*(+b.qty||0);if(p!=null){total+=p;cost+=(+b.buyPrice||0)*(+b.qty||0);}")
 t=t.replace('${p.toFixed(2)}','${M(p)}')
 t=t.replace('<h2>체크한 종목 관리</h2>','<h2>체크한 종목 관리</h2><p class="note">추천 기간이 지나도 저장된 매수 기록을 유지합니다. 현재 추천·수락 목록에 없는 종목의 최신 평가가는 미확정(–)으로 표시합니다.</p>')
 t=t.replace("function get(r)","function tradeBadge(value,closed=false){const kind=value==='익절'?'exit-profit':value==='손절'?'exit-loss':closed?'exit-flat':'holding';return `<span class=\"trade-state ${kind}\">${closed?'청산 · ':''}${E(value)}</span>`}function signalBadge(r){return r.open_at_end===false&&r.exit_result?tradeBadge(r.exit_result,true):tradeBadge(r.state||'미확정')}function bookBadge(b,p){return b.status!=='sold'?tradeBadge('보유'):p==null?tradeBadge('매도 · 가격 미확정'):tradeBadge(p>1e-8?'익절':p < -1e-8?'손절':'본전',true)}function get(r)")
 t=t.replace("<td>${r.state}</td>","<td>${signalBadge(r)}</td>")
 t=t.replace("<option value=sold>매도완료</option></select></td>","<option value=sold>매도완료</option></select> ${bookBadge(b,p)}</td>")
 t=t.replace("let px=b.status==='sold'&&b.sellPrice!=null?+b.sellPrice:r.current,p=px==null||b.buyPrice==null?null:(+px-(+b.buyPrice))*(+b.qty||0);","let px=b.status==='sold'?(b.sellPrice!=null&&String(b.sellPrice).trim()!==''&&Number.isFinite(+b.sellPrice)&&+b.sellPrice>0?+b.sellPrice:null):r.current,p=px==null||b.buyPrice==null||!(+b.buyPrice>0)||!(+b.qty>0)?null:(+px-(+b.buyPrice))*(+b.qty);")
 t=t.replace("${p>=0?'pos':'neg'}","${p==null?'':p>=0?'pos':'neg'}")
 t=t.replace("<a href=\"best5-trade-journal.html\">실제 체결 매매일지·6개월 보유</a>","<a href=\"best5-daily-trades.html\">모의 매매 내역·최근 6개월</a>")
 t=t.replace("<h2>체크한 종목 관리</h2>","<h2>체크한 종목 관리 · 익절/손절</h2><p class=\"small\"><span class=\"trade-state exit-profit\">익절</span> 손익 양수 · <span class=\"trade-state exit-loss\">손절</span> 손익 음수 · <span class=\"trade-state exit-flat\">본전·보유</span> · 청산 사유는 결과 옆에서 확인할 수 있습니다.</p><p class=\"small\">개인 장부는 입력한 실제 매수가·매도가·수량으로 결과를 구분합니다. 매도가 미입력 시 손익을 확정하지 않습니다.</p>")
 html=t.replace('__TODAY__',str(TODAY)).replace('__CUTOFF__',str(CUTOFF.date())).replace('__LATEST__',latest).replace('__DATA__',data);OUT.write_text(html,encoding='utf-8');pd.DataFrame(recs).to_csv(R/"best5_recommendations_last7d.csv",index=False,encoding='utf-8-sig');print(f"recommendations={len(recs)} latest={latest} size={OUT.stat().st_size:,}")
if __name__=='__main__':main()
