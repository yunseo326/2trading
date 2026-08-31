"""요청 기준일 최신 완료 거래일 기준 Best5 6개월 자연강도 보유 포지션."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
import backtest_top5_channel_combinations as top5
from analyze_feature_combinations import atom_mask
from build_best5_trade_journal import replay
from universe import load_sp500_universe

ROOT=Path(__file__).parent; R=ROOT/'results'; CACHE=ROOT/'cache'/'prices'
END=pd.Timestamp('2026-08-31'); START=END-pd.DateOffset(months=6)
SPECS=[('S8','S8 변동성 돌파',10),('RMSE2','RMSE×2 하단 기준선',5),('S3','S3 Darvas Box',10),('S13','S13 NR7',10),('TKFIB','전환선·기준선+피보나치',5)]

def price(t):
 p=CACHE/f'{t}_1d_10y.parquet'
 if not p.exists(): return None
 d=pd.read_parquet(p).sort_index(); d.index=pd.to_datetime(d.index).tz_localize(None)
 d=d.rename(columns=lambda x:str(x).title()).dropna(subset=['Open','High','Low','Close'])
 return d

def top_rows(tickers):
 out={k:[] for k in ('S8','S3','S13')}
 for n,t in enumerate(tickers,1):
  d=price(t)
  if d is None: continue
  sig=top5.signals(d); o,h,l,c=(d[x].astype(float) for x in ('Open','High','Low','Close'))
  scores={'S8':(c/(o+.5*(h-l).shift(1))-1)*100,'S3':(c/h.rolling(20).max().shift(1)-1)*100,'S13':(c/h.shift(1)-1)*100}
  for code in out:
   for x in top5.standalone_trades(t,d,sig,code):
    if x['entry_date'] < START: continue
    x['entry_price']=float(d.loc[x['entry_date'],'Open']); x['exit_price']=x['entry_price']*(1+x['return_pct']/100)
    x['selection_score']=float(scores[code].loc[x['event_date']]); out[code].append(x)
  if n%100==0: print(f'top5 {n}/{len(tickers)}',flush=True)
 return {k:pd.DataFrame(v) for k,v in out.items()}

def channels():
 d=pd.read_csv(R/'channel_aug31_backtest_below.csv',parse_dates=['event_date','entry_date','exit_date'])
 d=d[(d.channel=='rmse')&(d.mult==2)&(d.entry_date>=START)&d.entry_price.notna()].copy(); d['selection_score']=d.dev_pct.abs()
 feat=pd.read_parquet(R/'features_1d_aug31.parquet'); a=pd.read_csv(R/'feature_combinations_oos.csv'); meta=json.loads((R/'feature_combinations_metadata.json').read_text(encoding='utf-8'))
 atoms={x['name']:x for x in meta['below']['atoms']}; row=a.loc[45]; cols=sorted({atoms[x.strip()]['col'] for x in row.combination.split('+')})
 m=d.merge(feat[['ticker','bar_idx',*cols]],on=['ticker','bar_idx'],how='left'); mask=pd.Series(True,index=m.index)
 for name in (x.strip() for x in row.combination.split('+')): mask &= atom_mask(m,atoms[name])
 return d,m.loc[mask,d.columns].copy()

def main():
 u=load_sp500_universe(prefer_cache=True); meta=u.set_index('ticker')[['name','sector']].to_dict('index')
 ts=top_rows(u.ticker.tolist()); rmse,tkfib=channels(); frames={'S8':ts['S8'],'S3':ts['S3'],'S13':ts['S13'],'RMSE2':rmse,'TKFIB':tkfib}
 holds=[]
 for code,label,cap in SPECS:
  frame=frames[code].copy()
  # 데이터 종료 때문에 평가만 끝난 포지션은 실제 청산이 아니다. 재생기가 종료일
  # 신규 진입 전에 강제청산하지 않도록 가상 청산일을 다음 날로 미룬다.
  if code in ('S8','S3','S13'):
   still_open=(frame.exit_date.eq(END)&frame.exit_reason.eq('horizon'))
  else:
   still_open=frame.get('data_truncated',False).fillna(False) | frame.exit_reason.str.endswith('_data_end')
  frame.loc[still_open,'exit_date']=END+pd.Timedelta(days=1)
  rows,_=replay(code,label,frame,cap,'natural_strength')
  holds.extend(x for x in rows if x['open_at_end'])
 d=pd.DataFrame(holds); d['name']=d.ticker.map(lambda x:meta.get(x,{}).get('name','')); d['sector']=d.ticker.map(lambda x:meta.get(x,{}).get('sector',''))
 d=d.sort_values(['strategy_label','strength'],ascending=[True,False]); d.to_csv(R/'best5_six_month_natural_holdings_2026-08-31.csv',index=False,encoding='utf-8-sig')
 rows=''.join(f'<tr><td>{x.strategy_label}</td><td><b>{x.ticker}</b> {x.name}</td><td>{x.sector}</td><td>{x.entry_date}</td><td>{x.entry_price:.2f}</td><td>{x.exit_price:.2f}</td><td>{x.return_pct:+.2f}%</td><td>{x.strength:.2f}</td></tr>' for x in d.itertuples())
 html=f'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 6개월 자연강도 보유 — 2026-08-28</title><style>body{{font-family:Arial,"Noto Sans KR",sans-serif;background:#f6f8fb;color:#172033;margin:0}}main{{max-width:1300px;margin:auto;padding:28px 14px}}a{{color:#2563eb}}.note{{background:#fff8df;border:1px solid #dfc56d;border-radius:10px;padding:14px}}table{{border-collapse:collapse;width:100%;min-width:1000px;background:#fff}}th,td{{padding:8px;border-bottom:1px solid #e5e7eb;text-align:right;white-space:nowrap}}th:nth-child(-n+4),td:nth-child(-n+4){{text-align:left}}.scroll{{overflow:auto;border:1px solid #dce2ea;border-radius:10px}}</style><main><nav><a href="best5-trade-journal.html">8/10 매매일지</a> · <a href="best5-recommendation-manager.html">최근 추천</a></nav><h1>6개월 자연강도 매매 시 보유 종목</h1><p>기간 {START.date()}~{END.date()} · 최신 완료 거래일 2026-08-28 · {len(d)}포지션 / 중복 제거 {d.ticker.nunique()}티커</p><p class="note">미국 8월 31일 장 시작 전이므로 8월 31일 종가는 아직 없습니다. Best5 전략별 독립 포트폴리오를 모두 자연강도 우선으로 재생했습니다. 같은 전략 안에서는 동일 티커 추가매수가 없고, 청산 뒤 재진입만 허용합니다. 전략 간 같은 티커 중복은 유지합니다.</p><div class="scroll"><table><thead><tr><th>전략</th><th>종목</th><th>섹터</th><th>진입일</th><th>진입가</th><th>8/28 평가가</th><th>평가수익률</th><th>자연강도/이탈폭</th></tr></thead><tbody>{rows}</tbody></table></div></main>'''
 html=html.replace('2026-08-28',str(END.date())).replace('8/28 평가가',f'{END.month}/{END.day} 평가가').replace('미국 8월 31일 장 시작 전이므로 8월 31일 종가는 아직 없습니다.','미국 8월 31일 종가까지 반영했습니다.')
 (ROOT/'reports'/'best5-six-month-holdings-2026-08-31.html').write_text(html,encoding='utf-8')
 print(f'holdings={len(d)} unique={d.ticker.nunique()}')
if __name__=='__main__':main()
