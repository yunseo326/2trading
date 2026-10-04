"""최신 완료 거래일 기준 Best5 일일 행동·보유 대시보드."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import build_best5_aug28_holdings as base
from build_best5_trade_journal import replay
from report_design import CSS, FONTS, dot
from universe import load_daily_usable_universe

ROOT=Path(__file__).parent; R=ROOT/'results'; CACHE=ROOT/'cache'/'prices'; REPORT=ROOT/'reports'/'best5-daily-dashboard.html'
SPECS=[('S8','S8 변동성 돌파',10),('RMSE2','RMSE×2 하단 기준선',5),('S3','S3 Darvas Box',10),('S13','S13 NR7',10)]
STRATEGY_ORDER={code:i for i,(code,_,_) in enumerate(SPECS)}
FAMILY={'S8':'돌파','S3':'돌파','S13':'돌파','RMSE2':'채널'}

def price(t):
 p=CACHE/f'{t}_1d_10y.parquet'
 if not p.exists(): return None
 d=pd.read_parquet(p).sort_index();d.index=pd.to_datetime(d.index).tz_localize(None);d=d.rename(columns=lambda x:str(x).title())
 return d.dropna(subset=['Open','High','Low','Close'])

def latest_date(tickers):
 dates=[price(t).index.max() for t in tickers if price(t) is not None]
 return min(dates)

def channels(start,allowed_tickers=None):
 # RMSE2 선택규칙: 2026-09-01 매매일지 사후분석 결과를 반영한다
 # (results/best5-journal-analysis.html 4·5절). 강도(|dev_pct|)순 우선,
 # 같은 날 후보 중 거래량 급증 상위10%는 맨 뒤로 민다.
 #
 # TKFIB(전환선·기준선+피보나치)는 2026-09-01 78개 전략 카탈로그 사후평가에서
 # 제외했다(results/best5-catalog-analysis.html). 2023~2026 클린 표본에서
 # RMSE2 기준선보다 CAGR이 11.2%p 낮고(15.07% vs 26.29%), 원자 임계값이 적합된
 # 2016~2022 구간을 빼면 카탈로그 순위가 6위→21위로 내려앉는다. TKFIB는
 # RMSE2의 부분집합(필터를 얹은 것)이라 걷어내면 자연히 RMSE2로 흡수된다.
 d=pd.read_csv(R/'channel_daily_backtest_below.csv',parse_dates=['event_date','entry_date','exit_date'])
 d=d[(d.channel=='rmse')&(d.mult==2)&(d.entry_date>=start)&d.entry_price.notna()].copy();d['selection_score']=d.dev_pct.abs()
 if allowed_tickers is not None:d=d[d.ticker.isin(allowed_tickers)]
 return base.add_vol_ratio_filter(d)

def select_pending(rows):
 """전략별 최신 신호를 기존 당일 우선순위와 cap으로 제한한다."""
 if not rows:return []
 limits={code:cap for code,_,cap in SPECS};labels={code:label for code,label,_ in SPECS};out=[]
 for code,g in pd.DataFrame(rows).groupby('strategy',sort=False):
  g=g.sort_values(['selection_score','ticker'],ascending=[False,True],na_position='last').head(limits[code])
  for rank,x in enumerate(g.to_dict('records'),1):
   x['strategy_label']=labels[code];x['selection_rank']=rank;x['strength']=x['selection_score']
   x['current']=float(price(x['ticker']).iloc[-1].Close);x['name']=x.get('name','')
   x['stop_from_current_pct']=(x['stop']/x['current']-1)*100 if x.get('stop') is not None else None
   x['stop_distance_pct']=(x['current']/x['stop']-1)*100 if x.get('stop') is not None else None
   x['entry_return_pct']=None
   x['target_gain_pct']=x['target_progress_pct']=x['target_distance_pct']=None
   x['remaining_exit_bars']=int(base.top5.HORIZON);x['remaining_exit_text']='체결 후 최대 60거래일'
   out.append(x)
 return out

def pending_channel_rows(events,end):
 """최신 RMSE2 하단 신호를 실제 다음 시가가 생기기 전 후보로 만든다."""
 d=events[(events.source=='channel')&(events.fit_mode=='rolling')&(events.channel=='rmse')&
          (events.mult==2)&(events.side=='below')&(events.date==pd.Timestamp(end))].copy()
 if d.empty:return []
 ratios=[]
 for ticker in d.ticker:
  p=price(ticker)
  ratios.append(float(p.Volume.iloc[-1]/p.Volume.rolling(20).mean().iloc[-1]) if p is not None and 'Volume' in p else np.nan)
 d['vol_ratio']=ratios;day_pct=d.vol_ratio.rank(pct=True,ascending=True)
 d['selection_score']=np.where(day_pct.fillna(0)<.9,d.dev_pct.abs(),-1.0)
 return [{'strategy':'RMSE2','ticker':x.ticker,'event_date':pd.Timestamp(x.date),
          'entry_date':'','entry_price':None,'stop':None,'target':None,
          'selection_score':float(x.selection_score),'state':'다음 거래일 시가 대기'}
         for x in d.itertuples()]

def enrich(x,events):
 d=price(x['ticker']);cur=float(d.iloc[-1].Close);x['current']=cur;x['stop']=None;x['target']=None
 dt=pd.Timestamp(x['event_date']);i=d.index.get_loc(dt)
 if x['strategy'] in ('S8','S3','S13'):
  sig=base.top5.signals(d);close=float(d.iloc[i].Close);atr=float(sig.iloc[i].atr)
  stop=close-max(2.5*atr,.025*close)
  if x['strategy']=='S3':stop=min(stop,float(sig.iloc[i].s3_box_bottom))
  x['stop']=stop;x['target']=float(x['entry_price'])+base.top5.RR[x['strategy']]*(float(x['entry_price'])-stop)
 else:
  hit=events[(events.ticker==x['ticker'])&(events.date==pd.Timestamp(x['event_date']))&(events.channel=='rmse')&(events.mult==2)]
  if len(hit):x['target']=float(hit.iloc[0].trend_price)
 x['stop_distance_pct']=None if x['stop'] is None else (cur/x['stop']-1)*100
 x['stop_from_current_pct']=None if x['stop'] is None else (x['stop']/cur-1)*100
 x['target_distance_pct']=None if x['target'] is None else (x['target']/cur-1)*100
 entry=float(x['entry_price'])
 x['entry_return_pct']=None if entry==0 else (cur/entry-1)*100
 x['target_gain_pct']=None if x['target'] is None or entry==0 else (x['target']/entry-1)*100
 x['target_progress_pct']=None if x['target'] is None or x['target']==entry else (cur-entry)/(x['target']-entry)*100
 remaining=max(0,int(base.top5.HORIZON)-(len(d)-1-i))
 x['remaining_exit_bars']=remaining
 x['remaining_exit_text']='최대 보유기간 도달' if remaining==0 else f'최대 {remaining}거래일 (약 {remaining/5:.1f}주)'
 return x

def table(rows,title):
 def n(v):return '–' if v is None or not np.isfinite(float(v)) else f'{float(v):.2f}'
 def pct(v):return '–' if v is None or not np.isfinite(float(v)) else f'{float(v):+.1f}%'
 def price_pct(price,change):
  return '–' if price is None or not np.isfinite(float(price)) else f'{float(price):.2f} <span class="price-pct">({pct(change)})</span>'
 def raw(v):return '' if v is None or not np.isfinite(float(v)) else str(float(v))
 def return_class(v):return '' if v is None or not np.isfinite(float(v)) else ('pos' if float(v)>=0 else 'neg')
 def badge(x):return f' <span class="dup">중복 {x["duplicate_count"]}전략</span>' if x.get('duplicate_count',1)>1 else ''
 def dates(x):
  if x.get('state')=='다음 거래일 시가 대기':return f"{pd.Timestamp(x['event_date']).date()} → 다음 거래일"
  return x.get('entry_date','')
 body=''.join(f"<tr data-strategy=\"{x['strategy']}\" data-entry-date=\"{x.get('entry_date','')}\" data-target-progress=\"{raw(x.get('target_progress_pct'))}\" data-remaining-exit=\"{raw(x.get('remaining_exit_bars'))}\"><td class=\"labelcell\">{dot(FAMILY.get(x['strategy'],'채널'))}{x['strategy_label']}</td><td><b>{x['ticker']}</b>{badge(x)} {x.get('name','')}</td><td>{dates(x)}</td><td class=\"{return_class(x.get('entry_return_pct'))}\">{pct(x.get('entry_return_pct'))}</td><td>{n(x.get('entry_price'))}</td><td>{n(x.get('current'))}</td><td>{price_pct(x.get('stop'),x.get('stop_from_current_pct'))}</td><td>{price_pct(x.get('target'),x.get('target_gain_pct'))}</td><td>{pct(x.get('target_progress_pct'))}</td><td>{pct(x.get('target_distance_pct'))}</td><td>{x.get('remaining_exit_text','–')}</td></tr>" for x in rows)
 sort_th=lambda label,key,default:f'<th class="sort-col" data-sort-key="{key}" data-default-dir="{default}" aria-sort="none"><button type="button" title="{label} 정렬">{label} <span>↕</span></button></th>'
 head=f'<th>전략</th><th>종목</th>{sort_th("신호일 / 진입일","entryDate","descending")}<th>진입 대비 수익률</th><th>진입가</th><th>현재가</th><th>손절가</th><th>목표가</th>{sort_th("목표 도달률","targetProgress","descending")}<th>목표까지</th>{sort_th("최대 청산까지","remainingExit","ascending")}'
 return f'<h2>{title} <small>{len(rows)}건</small></h2><div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body or "<tr><td colspan=11>해당 종목 없음</td></tr>"}</tbody></table></div>'

def replay_portfolios(frames,end):
 """각 전략을 독립 재생하고 현재 열린 포지션을 모두 합친다."""
 accepted=[];holds=[]
 for code,label,cap in SPECS:
  frame=frames[code].copy()
  if code in ('S8','S3','S13'):open_mask=frame.exit_date.eq(end)&frame.exit_reason.eq('horizon')
  else:open_mask=frame.data_truncated.fillna(False)|frame.exit_reason.str.endswith('_data_end')
  frame.loc[open_mask,'exit_date']=end+pd.Timedelta(days=1)
  rows,_=replay(code,label,frame,cap,'natural_strength');accepted.extend(rows)
  # replay.open_at_end는 마지막 후보 처리시점 기준이라, 대시보드 기준일 전에 이미
  # 만기청산된 거래가 남을 수 있다. 실제 청산일이 기준일 뒤인 포지션만 보유로 본다.
  holds.extend(x for x in rows if pd.Timestamp(x['exit_date'])>end)
 return accepted,holds

def main():
 u,quality=load_daily_usable_universe(prefer_cache=True);tickers=u.ticker.tolist();allowed=set(tickers);meta=u.set_index('ticker')[['name','sector']].to_dict('index');end=pd.Timestamp(quality['expected_market_date']) if quality else latest_date(tickers);start=end-pd.DateOffset(months=6)
 base.END=end;base.START=start;ts=base.top_rows(tickers);rmse=channels(start,allowed);frames={'S8':ts['S8'],'S3':ts['S3'],'S13':ts['S13'],'RMSE2':rmse}
 events=pd.read_parquet(R/'events_1d_daily.parquet');events['date']=pd.to_datetime(events.date);events=events[events.ticker.isin(allowed)]
 accepted,holds=replay_portfolios(frames,end)
 for x in accepted:
  x['name']=meta.get(x['ticker'],{}).get('name','')
  if x['open_at_end'] or x['exit_date']==str(end.date()):enrich(x,events)
 priority=lambda x:STRATEGY_ORDER.get(x['strategy'],len(STRATEGY_ORDER))
 pending_source=ts.get('_pending',pd.DataFrame()).to_dict('records')+pending_channel_rows(events,end)
 for x in pending_source:x['name']=meta.get(x['ticker'],{}).get('name','')
 pending=sorted(select_pending(pending_source),key=lambda x:(priority(x),-x['strength']))
 confirmed=sorted([x for x in holds if x['entry_date']==str(end.date())],key=lambda x:(priority(x),-x['strength']))
 sells=sorted([x for x in accepted if not x['open_at_end'] and x['exit_date']==str(end.date()) and not x['exit_reason'].endswith('data_end') and x['exit_reason']!='horizon'],key=priority)
 watch=sorted([x for x in holds if (x.get('target_distance_pct') is not None and x['target_distance_pct']<=5) or (x.get('stop_distance_pct') is not None and x['stop_distance_pct']<=5)],key=lambda x:(priority(x),x['target_distance_pct'] if x.get('target_distance_pct') is not None else float('inf')))
 near=sorted([x for x in holds if x.get('target_distance_pct') is not None],key=lambda x:(priority(x),x['target_distance_pct']))
 counts=pd.Series([x['ticker'] for x in holds]).value_counts().to_dict()
 for x in holds:x['duplicate_count']=counts.get(x['ticker'],1)
 overlap=sorted([x for x in holds if x['duplicate_count']>1],key=lambda x:(x['ticker'],x['strategy_label']))
 holds=sorted(holds,key=lambda x:(priority(x),x['entry_date'],x['ticker']))
 pd.DataFrame(holds).to_csv(R/'best5_daily_holdings.csv',index=False,encoding='utf-8-sig')
 actions=[dict(x,action='다음 거래일 시가 대기') for x in pending]+[dict(x,action='기준일 체결(백테스트)') for x in confirmed]+[dict(x,action='기준일 청산') for x in sells]+[dict(x,action='주의') for x in watch]
 pd.DataFrame(actions).to_csv(R/'best5_daily_actions.csv',index=False,encoding='utf-8-sig')
 style=CSS+'.page.narrow .split-2{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px}.page.narrow table{min-width:1150px}.page.narrow th:nth-child(3),.page.narrow td:nth-child(3){text-align:left}'
 sort_js='''<script>document.querySelectorAll('.sort-col button').forEach(btn=>btn.addEventListener('click',()=>{const th=btn.closest('th'),table=btn.closest('table'),body=table.tBodies[0],key=th.dataset.sortKey,rows=[...body.rows].filter(r=>r.dataset.entryDate);let next=th.getAttribute('aria-sort')==='none'?th.dataset.defaultDir:(th.getAttribute('aria-sort')==='descending'?'ascending':'descending');const value=r=>key==='entryDate'?r.dataset.entryDate:(r.dataset[key]===''?null:Number(r.dataset[key]));const cmp=(a,b)=>{const av=value(a),bv=value(b);if(av===null)return bv===null?0:1;if(bv===null)return -1;const c=key==='entryDate'?av.localeCompare(bv):av-bv;return next==='ascending'?c:-c};const strategyOrder=[...new Set(rows.map(r=>r.dataset.strategy))];strategyOrder.forEach(strategy=>rows.filter(r=>r.dataset.strategy===strategy).sort(cmp).forEach(r=>body.appendChild(r)));table.querySelectorAll('.sort-col').forEach(x=>{if(x!==th){x.setAttribute('aria-sort','none');x.querySelector('span').textContent='↕'}});th.setAttribute('aria-sort',next);btn.querySelector('span').textContent=next==='ascending'?'▲':'▼';}));</script>'''
 guide='''<details class="guide" open><summary>실전 운용 흐름과 대시보드 사용 안내</summary><p><b>6개월 롤링 현재 보유:</b> 매일 최신 완료 거래일까지 직전 6개월의 신호·체결·청산을 다시 이어서 재생하고, 아직 청산되지 않은 포지션을 유지합니다. 신규 체결은 다음 실행부터 이 목록에 추가되고 손절·목표·채널 복귀·기간 만료 종목은 빠집니다. 여기서 6개월은 재생 구간이며 개별 종목을 6개월씩 보유한다는 뜻은 아닙니다. 개별 포지션의 최대 보유기간은 60거래일입니다.</p><p><b>다음 거래일 시가 대기:</b> 기준일 종가까지 확정된 신호입니다. 아직 다음 거래일 시가가 없으므로 진입가와 목표가는 미확정(–)이며, 신호일 종가를 진입가로 대신 사용하지 않습니다. 실제 주문 체결가는 갭과 슬리피지로 백테스트의 시가 가정과 다를 수 있습니다. 후보 목록은 전략별 동일일 선택 순위와 cap을 적용한 스크리닝 결과입니다.</p><p><b>실제 매매 기록:</b> 이 보유 목록은 전략 규칙에 따른 모의 재생 결과입니다. 실제 주문의 체결 여부·수량·체결가는 상단의 <a href="best5-recommendation-manager.html">ATR 종목 스크리닝</a> 장부에 따로 기록해야 합니다.</p><p><b>가격 옆 퍼센트:</b> 손절가 괄호 안 수치는 현재가 대비 변동률이고, 목표가 괄호 안 수치는 진입가 대비 목표수익률입니다(포지션마다 고정값). 오른쪽의 <b>목표까지</b> 열은 현재가 기준으로 목표가까지 남은 거리입니다. <b>목표 도달률:</b> 진입가를 0%, 목표가를 100%로 계산합니다. 음수는 진입가 반대 방향, 100% 초과는 목표가 돌파를 뜻합니다. <b>최대 청산까지</b>는 신호일로부터 60거래일 제한의 잔여치이며, 손절·목표 도달·채널 복귀 시 더 일찍 청산될 수 있습니다.</p><p><b>전략 고정 정렬:</b> 진입일·목표 도달률·최대 청산까지 제목을 누르면 전략 표시 순서는 그대로 유지되고, 각 전략 안의 종목만 따로 정렬됩니다.</p><p><b>ATR 기반 버전:</b> S8·S3의 같은 날 후보는 ATR%(14일 ATR/종가)가 높은 순으로 선별합니다. S13은 기존 돌파폭, RMSE2는 이탈강도+거래량 급증 제외 기준을 사용합니다. 아래 목록은 연구용 결과이며, 채널 하단 전략은 고정 손절이 없습니다.</p><p><b>2026-09-01 TKFIB 제외:</b> 78개 전략 카탈로그 사후평가에서 TKFIB(전환선·기준선+피보나치)가 2023~2026 표본 밖 구간에서 RMSE2 기준선보다 CAGR 11.2%p 낮은 것을 확인해 Best5에서 뺐습니다. 현재 4개 전략을 운용합니다. 자세한 근거는 <a href="best5-catalog-analysis.html">78개 전략 카탈로그 사후평가</a> 참고.</p></details>'''
 nav='<nav class="top"><a href="current-best5-dashboard.html">Best5</a><a href="best5-recommendation-manager.html">ATR 종목 스크리닝</a><a href="best5-journal-analysis.html">매매일지 분석</a><a href="best5-catalog-analysis.html">전략 카탈로그 분석</a></nav>'
 statbar=f'''<div class="statbar"><div class="stat"><b>{end.date()}</b><span>완료 데이터 기준일</span></div><div class="stat"><b>{len(holds)}</b><span>6개월 롤링 보유</span></div><div class="stat"><b>{len(set(x['ticker'] for x in holds))}</b><span>보유 종목</span></div><div class="stat"><b>{len(pending)}</b><span>다음 시가 대기</span></div><div class="stat"><b>{len(confirmed)}</b><span>기준일 체결(백테스트)</span></div><div class="stat"><b>{len(sells)}</b><span>기준일 청산</span></div></div>'''
 excluded=(quality or {}).get('issues',[]);quality_note='' if not excluded else f'''<div class="note"><b>부분 데이터:</b> {len(excluded)}종목은 {end.date()} 가격이 완성되지 않아 오늘 계산에서 제외했습니다: {', '.join(x['ticker'] for x in excluded)}. 상세 원인은 일일 갱신 상태 로그에 기록됩니다.</div>'''
 html=f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 일일 매매 대시보드</title>{FONTS}<style>{style}</style></head><body><div class="page narrow"><main>{nav}<span class="eyebrow">Best5 · Daily Dashboard</span><h1>Best5 일일 매매 대시보드</h1><p class="dek">직전 6개월 전략 재생에서 이어지는 현재 보유 포지션과 최신 완료 거래일의 다음 시가 대기 후보를 함께 관리합니다.</p>{quality_note}{statbar}<div class="split-2"><div>{table(confirmed,'기준일 체결 (백테스트 기록)')}</div><div>{table(sells,'기준일 청산')}</div></div>{table(watch,'주의 깊게 볼 보유 종목')}{table(overlap,'중복 종목 모아보기')}{table(near[:20],'목표가에 가까운 종목 TOP 20')}{table(holds,'6개월 롤링 현재 보유 포지션')}{table(pending,'다음 거래일 시가 대기 후보')}{guide}<footer>연구용 결과입니다. 투자 조언이 아닙니다. 채널 하단 전략은 고정 손절이 없습니다.</footer></main></div>{sort_js}</body></html>'''
 REPORT.write_text(html,encoding='utf-8');print(f'asof={end.date()} holdings={len(holds)} pending={len(pending)} confirmed={len(confirmed)} sells={len(sells)} watch={len(watch)}')
if __name__=='__main__':main()
