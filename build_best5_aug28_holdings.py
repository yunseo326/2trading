"""요청 기준일 최신 완료 거래일 기준 Best5 6개월 자연강도 보유 포지션."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
import backtest_top5_channel_combinations as top5
from build_best5_trade_journal import replay
from universe import load_sp500_universe
from report_design import CSS, FONTS

ROOT=Path(__file__).parent; R=ROOT/'results'; CACHE=ROOT/'cache'/'prices'
END=pd.Timestamp('2026-08-31'); START=END-pd.DateOffset(months=6)
# TKFIB(전환선·기준선+피보나치)는 2026-09-01 78개 전략 카탈로그 사후평가에서
# 제외했다(results/best5-catalog-analysis.html). 2023~2026 클린 표본에서 아래
# RMSE2 기준선보다 CAGR이 11.2%p 낮고(15.07% vs 26.29%), 원자 임계값이 적합된
# 2016~2022 구간을 빼면 카탈로그 순위가 6위→21위로 내려앉는다. TKFIB는
# RMSE2에 필터를 하나 더 얹은 부분집합이라 걷어내면 그 슬롯은 RMSE2로 흡수된다.
SPECS=[('S8','S8 변동성 돌파',10),('RMSE2','RMSE×2 하단 기준선',5),('S3','S3 Darvas Box',10),('S13','S13 NR7',10)]

def price(t):
 p=CACHE/f'{t}_1d_10y.parquet'
 if not p.exists(): return None
 d=pd.read_parquet(p).sort_index(); d.index=pd.to_datetime(d.index).tz_localize(None)
 d=d.rename(columns=lambda x:str(x).title()).dropna(subset=['Open','High','Low','Close'])
 return d

def top_rows(tickers):
 # 2026-09-01 매매일지 사후분석: S8·S3는 같은 날 후보 정렬을 기존 자연강도 공식
 # (돌파폭/박스이탈폭 비율)에서 ATR%(=ATR/종가)로 바꾼다. 후보 신호 71만건 전수
 # 검정에서 ATR% 상위 후보가 학습·검증 두 구간 전부, 슬롯 5~20개 전부에서 더 높은
 # 수익률을 냈다(S8 CAGR 22.05%→41.11%, S3 20.43%→24.55%). S13은 같은 검정에서
 # 학습구간(P1) 성과가 악화돼(13.06%→8.08%) 기존 공식을 유지한다.
 # results/best5-journal-analysis.html 3·4·5절 참고.
 out={k:[] for k in ('S8','S3','S13')}; pending=[]
 for n,t in enumerate(tickers,1):
  d=price(t)
  if d is None: continue
  sig=top5.signals(d); o,h,l,c=(d[x].astype(float) for x in ('Open','High','Low','Close'))
  atr_pct=sig.atr/c*100
  scores={'S8':atr_pct,'S3':atr_pct,'S13':(c/h.shift(1)-1)*100}
  for code in out:
   for x in top5.standalone_trades(t,d,sig,code):
    if x['entry_date'] < START: continue
    x['entry_price']=float(d.loc[x['entry_date'],'Open']); x['exit_price']=x['entry_price']*(1+x['return_pct']/100)
    x['selection_score']=float(scores[code].loc[x['event_date']]); out[code].append(x)
   # 마지막 완료 봉의 신호는 다음 거래일 시가가 아직 없어서 standalone_trades에
   # 들어가지 않는다. 종가를 가짜 진입가로 대입하지 않고 별도 대기 후보로 보존한다.
   if len(d) and d.index[-1].normalize()==pd.Timestamp(END).normalize() and bool(sig.iloc[-1][code]):
    close=float(c.iloc[-1]); atr=float(sig.iloc[-1].atr)
    stop=close-max(2.5*atr,.025*close)
    if code=='S3': stop=min(stop,float(sig.iloc[-1].s3_box_bottom))
    score=float(scores[code].iloc[-1])
    if np.isfinite(stop) and np.isfinite(score):
     pending.append({'strategy':code,'ticker':t,'event_date':d.index[-1],
      'entry_date':'','entry_price':None,'stop':stop,'target':None,
      'selection_score':score,'state':'다음 거래일 시가 대기'})
  if n%100==0: print(f'top5 {n}/{len(tickers)}',flush=True)
 out['_pending']=pending
 return {k:pd.DataFrame(v) for k,v in out.items()}

def add_vol_ratio_filter(d):
 """RMSE2: 강도(|dev_pct|)순 우선, 단 거래량 급증 후보는 맨 뒤로 민다.

 강제청산(-11.3%, 5.1%) 발생률이 20일 평균 대비 거래량 급증 구간에서 가장
 높다는 후향 분석 결과를 반영한다.

 급증 판정은 **같은 진입일 후보 안에서의 상위 10%**(횡단면 백분위)로 한다.
 전체 프레임의 `quantile(.9)`를 임계값으로 쓰면 그 프레임에 담긴 미래 데이터를
 참조하게 되어 룩어헤드다 — 2010~2026 전체로 검증했을 때 CAGR이 실제보다
 +6.80%p 부풀려졌다(전체표본 q90 24.27% vs 인과적 22.84%). 아래 방식은
 `tkfib_combined_score`와 같이 그날 후보만 보므로 실시간에도 동일하게 계산된다.
 """
 vr=pd.Series(np.nan,index=d.index)
 for t,g in d.groupby('ticker'):
  p=price(t)
  if p is None: continue
  ratio=(p.Volume/p.Volume.rolling(20).mean()).reindex(pd.to_datetime(g.event_date))
  vr.loc[g.index]=ratio.to_numpy()
 d=d.copy(); d['vol_ratio']=vr.to_numpy()
 day_pct=d.groupby('entry_date').vol_ratio.rank(pct=True,ascending=True)
 d['selection_score']=np.where(day_pct.fillna(0)<0.9,d.dev_pct.abs(),-1.0)
 return d

def channels():
 d=pd.read_csv(R/'channel_aug31_backtest_below.csv',parse_dates=['event_date','entry_date','exit_date'])
 d=d[(d.channel=='rmse')&(d.mult==2)&(d.entry_date>=START)&d.entry_price.notna()].copy(); d['selection_score']=d.dev_pct.abs()
 return add_vol_ratio_filter(d)

def main():
 u=load_sp500_universe(prefer_cache=True); meta=u.set_index('ticker')[['name','sector']].to_dict('index')
 ts=top_rows(u.ticker.tolist()); rmse=channels(); frames={'S8':ts['S8'],'S3':ts['S3'],'S13':ts['S13'],'RMSE2':rmse}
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
 nav='<nav class="top"><a href="best5-trade-journal.html">8/10 매매일지</a><a href="best5-recommendation-manager.html">최근 추천</a></nav>'
 html=(
  '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
  '<meta name="viewport" content="width=device-width,initial-scale=1">'
  '<title>Best5 6개월 자연강도 보유 — 2026-08-28</title>'
  +FONTS+'<style>'+CSS+'</style></head><body>'
  '<div class="page narrow"><main>'
  +nav+
  '<span class="eyebrow">Best5 · Six-Month Holdings</span>'
  '<h1>6개월 자연강도 매매 시 보유 종목</h1>'
  f'<p class="dek">기간 {START.date()}~{END.date()} · 최신 완료 거래일 2026-08-28 · '
  f'{len(d)}포지션 / 중복 제거 {d.ticker.nunique()}티커</p>'
  '<div class="note">미국 8월 31일 장 시작 전이므로 8월 31일 종가는 아직 없습니다. Best5 전략별 독립 '
  '포트폴리오를 모두 자연강도 우선으로 재생했습니다. 같은 전략 안에서는 동일 티커 추가매수가 없고, '
  '청산 뒤 재진입만 허용합니다. 전략 간 같은 티커 중복은 유지합니다.</div>'
  '<div class="scroll"><table><thead><tr><th>전략</th><th>종목</th><th>섹터</th><th>진입일</th>'
  f'<th>진입가</th><th>8/28 평가가</th><th>평가수익률</th><th>자연강도/이탈폭</th></tr></thead>'
  f'<tbody>{rows}</tbody></table></div>'
  '</main></div></body></html>'
 )
 html=html.replace('2026-08-28',str(END.date())).replace('8/28 평가가',f'{END.month}/{END.day} 평가가').replace('미국 8월 31일 장 시작 전이므로 8월 31일 종가는 아직 없습니다.','미국 8월 31일 종가까지 반영했습니다.')
 (ROOT/'reports'/'best5-six-month-holdings-2026-08-31.html').write_text(html,encoding='utf-8')
 print(f'holdings={len(d)} unique={d.ticker.nunique()}')
if __name__=='__main__':main()
