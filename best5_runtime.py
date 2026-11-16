"""Shared candidates, as-of portfolio replay and continuity checks for report and research."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import backtest_top5_channel_combinations as signals
from features.technical import compute_ichimoku_raw
from features.patterns import fibonacci_features
from portfolio_backtest import PortfolioPolicy, simulate_portfolio

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / 'results'
CONFIG_PATH = ROOT / 'best5_runtime.json'
SPECS = [('S8', 'S8 변동성 돌파', 10), ('RMSE2', 'RMSE×2 하단', 5),
         ('S3', 'S3 Darvas Box', 10), ('S13', 'S13 NR7', 10)]
LABELS = {c:l for c,l,_ in SPECS} | {'TKFIB':'전환선·기준선+피보나치'}


def config():
    return json.loads(CONFIG_PATH.read_text(encoding='utf-8'))


def fingerprint(paths):
    h = hashlib.sha256()
    for path in paths:
        path = Path(path)
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def engine_fingerprint():
    return fingerprint([CONFIG_PATH, Path(__file__), ROOT/'portfolio_backtest.py',
                        ROOT/'backtest_top5_channel_combinations.py'])


@lru_cache(maxsize=1024)
def price(ticker):
    p = ROOT/'cache/prices'/f'{ticker}_1d_10y.parquet'
    d = pd.read_parquet(p).sort_index().rename(columns=lambda c:str(c).title())
    d.index = pd.to_datetime(d.index).tz_localize(None).normalize()
    return d[~d.index.duplicated(keep='last')].dropna(subset=['Open','High','Low','Close'])


def local_context():
    q = json.loads((RESULTS/'daily_price_quality.json').read_text(encoding='utf-8'))
    end = pd.Timestamp(q['expected_market_date'])
    u = pd.read_csv(sorted((ROOT/'cache/universe').glob('sp500_*.csv'))[-1])
    excluded = {x['ticker'] for x in q.get('issues', [])}
    u = u[~u.ticker.isin(excluded)].copy()
    for ticker in u.ticker:
        if price(ticker).index.max() < end:
            raise ValueError(f'{ticker}: 가격 기준일이 {end.date()}에 미달합니다.')
    channel = pd.read_csv(RESULTS/'channel_daily_backtest_below.csv',
                          parse_dates=['event_date','entry_date','exit_date'])
    events = pd.read_parquet(RESULTS/'events_1d_daily.parquet')
    # Completeness must be checked against the price snapshot before constructing a report.
    state_path = RESULTS/'daily_update_state.json'
    events_end = pd.to_datetime(events.date).max()
    if events_end < end:
        raise ValueError(f'이벤트 기준일 {events_end.date()} < 가격 기준일 {end.date()}')
    return u, q, end, channel, events


def build_candidates(universe, end, channel, events, use_cache=True):
    cfg = config()
    start = pd.Timestamp(cfg['replay_start'])
    paths = [ROOT/'portfolio_backtest.py', Path(__file__), CONFIG_PATH,
             ROOT/'backtest_top5_channel_combinations.py', RESULTS/'channel_daily_backtest_below.csv',
             RESULTS/'events_1d_daily.parquet']
    paths += [ROOT/'cache/prices'/f'{t}_1d_10y.parquet' for t in sorted(universe.ticker)]
    digest = fingerprint(paths)
    cache = RESULTS/'best5_runtime_candidates.parquet'
    pending_cache = RESULTS/'best5_runtime_pending.parquet'
    marker = RESULTS/'best5_runtime_candidates.json'
    if use_cache and cache.exists() and pending_cache.exists() and marker.exists():
        meta = json.loads(marker.read_text(encoding='utf-8'))
        if meta.get('fingerprint') == digest:
            return pd.read_parquet(cache), pd.read_parquet(pending_cache), digest
    rows, pending = [], []
    old_start = signals.START
    signals.START = start-pd.Timedelta(days=7)
    for n, ticker in enumerate(sorted(universe.ticker), 1):
        p = price(ticker).loc[:end]
        s = signals.signals(p)
        o,h,l,c = (p[k].astype(float) for k in ('Open','High','Low','Close'))
        atr_pct = s.atr / c * 100
        old_scores = {'S8':(c/(o+.5*(h-l).shift(1))-1)*100,
                      'S3':(c/h.rolling(20).max().shift(1)-1)*100,
                      'S13':(c/h.shift(1)-1)*100}
        for code in ('S8','S3','S13'):
            for x in signals.standalone_trades(ticker,p,s,code):
                if x['entry_date'] < start:
                    continue
                dt = x['event_date']
                stop = float(c.loc[dt])-max(2.5*float(s.atr.loc[dt]),.025*float(c.loc[dt]))
                if code=='S3': stop=min(stop,float(s.s3_box_bottom.loc[dt]))
                rows.append(dict(x, strategy=code, original_score=float(old_scores[code].loc[dt]),
                    atr_score=float(atr_pct.loc[dt]) if code in ('S8','S3') else float(old_scores[code].loc[dt]),
                    stop=stop,target=x['entry_price']+signals.RR[code]*(x['entry_price']-stop)))
            if not p.empty and p.index[-1]==end and bool(s.iloc[-1][code]):
                stop=float(c.iloc[-1])-max(2.5*float(s.atr.iloc[-1]),.025*float(c.iloc[-1]))
                if code=='S3': stop=min(stop,float(s.s3_box_bottom.iloc[-1]))
                pending.append(dict(strategy=code,ticker=ticker,event_date=end,stop=stop,target=np.nan,
                    original_score=float(old_scores[code].iloc[-1]),
                    atr_score=float(atr_pct.iloc[-1]) if code in ('S8','S3') else float(old_scores[code].iloc[-1])))
        if n%100==0: print(f'[candidates] {n}/{len(universe)}',flush=True)
    signals.START = old_start

    d=channel[(channel.channel=='rmse')&(channel.mult==2)&channel.ticker.isin(set(universe.ticker)) &
              (channel.entry_date>=start)&(channel.entry_date<=end)].copy()
    ratio=[];tkfib=[]
    ev = events[(events.source=='channel')&(events.fit_mode=='rolling')&(events.channel=='rmse')&
                (events.mult==2)&(events.side=='below')].copy()
    ev['date']=pd.to_datetime(ev.date)
    targets=ev.set_index(['ticker','date']).trend_price.to_dict()
    for ticker,g in d.groupby('ticker'):
        p=price(ticker).loc[:end]
        vr=p.Volume/p.Volume.rolling(20).mean()
        ichi=compute_ichimoku_raw(p)
        bear=pd.Series((ichi.tenkan<ichi.kijun).to_numpy(),index=p.index)
        fib=pd.Series(fibonacci_features(p).fib_zone.to_numpy(),index=p.index)
        ratio.extend((i,float(vr.get(x.event_date,np.nan))) for i,x in g.iterrows())
        tkfib.extend(i for i,x in g.iterrows() if bool(bear.get(x.event_date,False)) and fib.get(x.event_date)=='0-23.6%')
    d['vol_ratio']=pd.Series(dict(ratio))
    rank=d.groupby('entry_date').vol_ratio.rank(pct=True)
    d['atr_score']=np.where(rank.fillna(0)<.9,d.dev_pct.abs(),-1.)
    for i,x in d.iterrows():
        rec=x.to_dict()
        rec.update(strategy='RMSE2',original_score=abs(x.dev_pct),stop=np.nan,
                   target=targets.get((x.ticker,x.event_date),np.nan),exit_timing='open' if x.exit_reason=='reversion' else 'close')
        rows.append(rec)
        if i in tkfib:
            rows.append(dict(rec,strategy='TKFIB'))
    last=ev[(ev.date==end)&ev.ticker.isin(set(universe.ticker))].copy()
    last['vol_ratio']=[float((price(t).Volume/price(t).Volume.rolling(20).mean()).loc[end]) for t in last.ticker]
    pct=last.vol_ratio.rank(pct=True)
    for (_,x),pr in zip(last.iterrows(),pct):
        pending.append(dict(strategy='RMSE2',ticker=x.ticker,event_date=end,stop=np.nan,target=np.nan,
                            original_score=abs(x.dev_pct),atr_score=abs(x.dev_pct) if pr<.9 else -1.))
    data=pd.DataFrame(rows).sort_values(['strategy','entry_date','ticker']).reset_index(drop=True)
    pd.DataFrame(pending).to_parquet(pending_cache,index=False)
    data.to_parquet(cache,index=False)
    marker.write_text(json.dumps({'fingerprint':digest,'as_of':str(end.date())}),encoding='utf-8')
    return data,pd.DataFrame(pending),digest


def variant_frame(data, version, code, start, end):
    d=data[(data.strategy==code)&(data.entry_date>=pd.Timestamp(start))&(data.entry_date<=pd.Timestamp(end))].copy()
    d['selection_score']=d.atr_score if version=='atr_v2' else d.original_score
    return d


def run_variant(data, version, start, end, include_tkfib=False):
    """Both the daily dashboard and comparison call this exact path."""
    specs=SPECS+([('TKFIB',LABELS['TKFIB'],5)] if include_tkfib else [])
    all_rows=[];curves={};summaries=[]
    for code,label,cap in specs:
        d=variant_frame(data,version,code,start,end)
        priority='fifo' if version=='best5_v1' and code in ('RMSE2','TKFIB') else 'score_desc'
        policy=PortfolioPolicy(f'{version}_{code}',cap,1/cap,priority)
        accepted=[]
        equity,summary=simulate_portfolio(d,policy,unique_ticker=True,as_of=pd.Timestamp(end),
                                         start_at=pd.Timestamp(start),accepted_sink=accepted)
        if not equity.empty:
            curves[code]=equity.set_index('date').nav
        for x in accepted:
            x['strategy']=code;x['strategy_label']=label;x['allocation']=x['selected_position_size']
            x['quantity']=x['selected_quantity'];x['strength']=x.get('selection_score')
            x['entry_price']=x['selected_entry_price'];x['state']='보유' if x['open_at_end'] else '청산'
        all_rows.extend(accepted)
        summaries.append(dict(summary,strategy=code))
    calendar=sorted(set().union(*(set(v.index) for v in curves.values())))
    nav=pd.DataFrame(index=pd.DatetimeIndex(calendar))
    for code,_,_ in specs:
        nav[code]=curves[code].reindex(nav.index).ffill().fillna(100000.) if code in curves else 100000.
    nav['nav']=nav.sum(axis=1)
    return all_rows,nav,summaries


def period_metrics(nav, rows, start, end):
    start,end=pd.Timestamp(start),pd.Timestamp(end)
    curve=nav['nav']
    prior=curve[curve.index<start]
    initial=float(prior.iloc[-1]) if len(prior) else 100000.*(len(nav.columns)-1)
    period=curve[(curve.index>=start)&(curve.index<=end)]
    if period.empty:
        return dict(return_pct=0.,mdd_pct=0.,trades=0,closed=0,win_rate_pct=None)
    values=np.r_[initial,period.to_numpy()]
    dd=values/np.maximum.accumulate(values)-1
    closed=[x for x in rows if not x['open_at_end'] and start<=pd.Timestamp(x['exit_date'])<=end]
    return dict(return_pct=(float(period.iloc[-1])/initial-1)*100,mdd_pct=float(dd.min()*100),
                trades=sum(start<=pd.Timestamp(x['entry_date'])<=end for x in rows),closed=len(closed),
                win_rate_pct=sum(x['return_pct']>0 for x in closed)/len(closed)*100 if closed else None)


def trade_id(x):
    return '|'.join([x['strategy'],str(x['ticker']),str(pd.Timestamp(x['event_date']).date()),
                     str(pd.Timestamp(x['entry_date']).date())])


def check_continuity(previous, current, prior_date):
    """New data may close a position, but cannot silently rewrite earlier accepted orders."""
    old={trade_id(x):x for x in previous}
    new={trade_id(x):x for x in current if pd.Timestamp(x['entry_date'])<=pd.Timestamp(prior_date)}
    changes=[]
    for k in old.keys()|new.keys():
        if k not in old or k not in new:
            changes.append(dict(id=k,reason='과거 수락 거래 편입/제외'));continue
        a,b=old[k],new[k]
        for field in ('entry_price','allocation','quantity'):
            if not np.isclose(float(a[field]),float(b[field]),rtol=1e-9,atol=1e-6):
                changes.append(dict(id=k,reason=f'{field} 변경'))
        if not a['open_at_end']:
            if str(pd.Timestamp(a['exit_date']).date())!=str(pd.Timestamp(b['exit_date']).date()) or not np.isclose(float(a['exit_price']),float(b['exit_price']),rtol=1e-9,atol=1e-6):
                changes.append(dict(id=k,reason='기존 청산 변경'))
    return changes


def safe_records(rows):
    return json.loads(pd.DataFrame(rows).to_json(orient='records',date_format='iso',force_ascii=False))
