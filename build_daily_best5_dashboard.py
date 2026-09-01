"""최신 완료 거래일 기준 Best5 일일 행동·보유 대시보드."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
import build_best5_aug28_holdings as base
from analyze_feature_combinations import atom_mask
from build_best5_trade_journal import replay
from universe import load_sp500_universe

ROOT=Path(__file__).parent; R=ROOT/'results'; CACHE=ROOT/'cache'/'prices'; REPORT=ROOT/'reports'/'best5-daily-dashboard.html'
SPECS=[('S8','S8 변동성 돌파',10),('RMSE2','RMSE×2 하단 기준선',5),('S3','S3 Darvas Box',10),('S13','S13 NR7',10),('TKFIB','전환선·기준선+피보나치',5)]

def price(t):
 p=CACHE/f'{t}_1d_10y.parquet'
 if not p.exists(): return None
 d=pd.read_parquet(p).sort_index();d.index=pd.to_datetime(d.index).tz_localize(None);d=d.rename(columns=lambda x:str(x).title())
 return d.dropna(subset=['Open','High','Low','Close'])

def latest_date(tickers):
 dates=[price(t).index.max() for t in tickers if price(t) is not None]
 return min(dates)

def channels(start):
 d=pd.read_csv(R/'channel_daily_backtest_below.csv',parse_dates=['event_date','entry_date','exit_date'])
 d=d[(d.channel=='rmse')&(d.mult==2)&(d.entry_date>=start)&d.entry_price.notna()].copy();d['selection_score']=d.dev_pct.abs()
 feat=pd.read_parquet(R/'features_1d_daily.parquet');a=pd.read_csv(R/'feature_combinations_oos.csv');meta=json.loads((R/'feature_combinations_metadata.json').read_text(encoding='utf-8'))
 atoms={x['name']:x for x in meta['below']['atoms']};row=a.loc[45];cols=sorted({atoms[x.strip()]['col'] for x in row.combination.split('+')})
 m=d.merge(feat[['ticker','bar_idx',*cols]],on=['ticker','bar_idx'],how='left');mask=pd.Series(True,index=m.index)
 for name in (x.strip() for x in row.combination.split('+')):mask&=atom_mask(m,atoms[name])
 return d,m.loc[mask,d.columns].copy()

def enrich(x,events):
 d=price(x['ticker']);cur=float(d.iloc[-1].Close);x['current']=cur;x['stop']=None;x['target']=None
 if x['strategy'] in ('S8','S3','S13'):
  sig=base.top5.signals(d);dt=pd.Timestamp(x['event_date']);i=d.index.get_loc(dt);close=float(d.iloc[i].Close);atr=float(sig.iloc[i].atr)
  stop=close-max(2.5*atr,.025*close)
  if x['strategy']=='S3':stop=min(stop,float(sig.iloc[i].s3_box_bottom))
  x['stop']=stop;x['target']=float(x['entry_price'])+base.top5.RR[x['strategy']]*(float(x['entry_price'])-stop)
 else:
  hit=events[(events.ticker==x['ticker'])&(events.date==pd.Timestamp(x['event_date']))&(events.channel=='rmse')&(events.mult==2)]
  if len(hit):x['target']=float(hit.iloc[0].trend_price)
 x['stop_distance_pct']=None if x['stop'] is None else (cur/x['stop']-1)*100
 x['target_distance_pct']=None if x['target'] is None else (x['target']/cur-1)*100
 return x

def table(rows,title):
 def n(v):return '–' if v is None or not np.isfinite(float(v)) else f'{float(v):.2f}'
 body=''.join(f"<tr><td>{x['strategy_label']}</td><td><b>{x['ticker']}</b> {x.get('name','')}</td><td>{x['entry_date']}</td><td>{n(x.get('entry_price'))}</td><td>{n(x.get('current'))}</td><td>{n(x.get('stop'))}</td><td>{n(x.get('target'))}</td><td>{n(x.get('target_distance_pct'))}%</td><td>{x.get('exit_reason','')}</td></tr>" for x in rows)
 return f'<h2>{title} <small>{len(rows)}건</small></h2><div class="scroll"><table><thead><tr><th>전략</th><th>종목</th><th>진입일</th><th>진입가</th><th>현재가</th><th>손절가</th><th>목표가</th><th>목표까지</th><th>상태/사유</th></tr></thead><tbody>{body or "<tr><td colspan=9>해당 종목 없음</td></tr>"}</tbody></table></div>'

def main():
 u=load_sp500_universe(prefer_cache=True);tickers=u.ticker.tolist();meta=u.set_index('ticker')[['name','sector']].to_dict('index');end=latest_date(tickers);start=end-pd.DateOffset(months=6)
 base.END=end;base.START=start;ts=base.top_rows(tickers);rmse,tkfib=channels(start);frames={'S8':ts['S8'],'S3':ts['S3'],'S13':ts['S13'],'RMSE2':rmse,'TKFIB':tkfib}
 events=pd.read_parquet(R/'events_1d.parquet');events['date']=pd.to_datetime(events.date);accepted=[];holds=[]
 for code,label,cap in SPECS:
  frame=frames[code].copy()
  if code in ('S8','S3','S13'):open_mask=frame.exit_date.eq(end)&frame.exit_reason.eq('horizon')
  else:open_mask=frame.data_truncated.fillna(False)|frame.exit_reason.str.endswith('_data_end')
  frame.loc[open_mask,'exit_date']=end+pd.Timedelta(days=1)
  rows,_=replay(code,label,frame,cap,'natural_strength');accepted.extend(rows);holds.extend(x for x in rows if x['open_at_end'])
 for x in accepted:
  x['name']=meta.get(x['ticker'],{}).get('name','')
  if x['open_at_end'] or x['exit_date']==str(end.date()):enrich(x,events)
 buys=sorted([x for x in holds if x['entry_date']==str(end.date())],key=lambda x:x['strength'],reverse=True)
 sells=[x for x in accepted if not x['open_at_end'] and x['exit_date']==str(end.date()) and not x['exit_reason'].endswith('data_end') and x['exit_reason']!='horizon']
 watch=[x for x in holds if (x.get('target_distance_pct') is not None and x['target_distance_pct']<=5) or (x.get('stop_distance_pct') is not None and x['stop_distance_pct']<=5)]
 near=sorted([x for x in holds if x.get('target_distance_pct') is not None],key=lambda x:x['target_distance_pct'])
 holds=sorted(holds,key=lambda x:(x['strategy_label'],x['entry_date'],x['ticker']))
 pd.DataFrame(holds).to_csv(R/'best5_daily_holdings.csv',index=False,encoding='utf-8-sig');pd.DataFrame(buys+sells+watch).to_csv(R/'best5_daily_actions.csv',index=False,encoding='utf-8-sig')
 style='''body{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans KR",sans-serif;background:#f6f8fb;color:#172033;margin:0}.wrap{max-width:1450px;margin:auto;padding:26px 14px 70px}a{color:#2563eb}.hero,.note{background:#fff;border:1px solid #dce2ea;border-radius:11px;padding:14px;margin:12px 0}.note{background:#fff8df;border-color:#dfc56d}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}.scroll{overflow:auto;border:1px solid #dce2ea;border-radius:10px;background:#fff}table{border-collapse:collapse;width:100%;min-width:1150px;font-size:12px}th,td{padding:7px;border-bottom:1px solid #e5e7eb;text-align:right;white-space:nowrap}th:nth-child(-n+3),td:nth-child(-n+3){text-align:left}small{color:#64748b}'''
 html=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 일일 매매 대시보드</title><style>{style}</style><div class="wrap"><nav><a href="current-best5-dashboard.html">Best5</a> · <a href="best5-recommendation-manager.html">매수 기록 관리</a></nav><div class="hero"><h1>Best5 일일 매매 대시보드</h1><p>기준일 {end.date()} · 6개월 자연강도 재생 · 보유 {len(holds)}포지션/{len(set(x['ticker'] for x in holds))}종목</p></div><p class="note">상단 행동 목록은 백테스트 규칙을 기계적으로 적용한 연구용 결과입니다. 채널 하단 전략은 고정 손절이 없으며 목표가는 신호 당시 채널 중심 복귀값입니다.</p><div class="grid"><div>{table(buys,'오늘 매수')}</div><div>{table(sells,'오늘 청산')}</div></div>{table(watch,'오늘 주의 깊게 볼 종목')}{table(near[:20],'목표가에 가까운 종목 TOP 20')}{table(holds,'전체 보유 종목')}</div>'''
 REPORT.write_text(html,encoding='utf-8');print(f'asof={end.date()} holdings={len(holds)} buys={len(buys)} sells={len(sells)} watch={len(watch)}')
if __name__=='__main__':main()
