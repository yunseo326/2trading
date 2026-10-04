"""S8의 특정 연도·종목 집중도를 현재 Best5 대조군과 비교한다.

연도 제거는 기존 일별 MTM 순수익률을 이어 붙인다. 종목 제거는 제거 뒤 빈 슬롯에
다른 후보가 들어오도록 71만 후보를 다시 재생하며, 이 빠른 재생의 MDD는 청산시점
프록시이므로 보고 결론에는 CAGR과 전략 순위만 사용한다.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from fast_portfolio import fast_sim
from build_best5_trade_journal import replay

ROOT=Path(__file__).parent
RESULTS=ROOT/"results"
STARTING_CAPITAL=100_000.0
START=pd.Timestamp("2016-01-01")
END=pd.Timestamp("2026-08-31")
STRATEGIES=("S8","S3","S13","RMSE2")
CAP={"S8":10,"S3":10,"S13":10,"RMSE2":5}
POSITION={"S8":.10,"S3":.10,"S13":.10,"RMSE2":.20}


def curve_from_returns(frame:pd.DataFrame, excluded_years:set[int]) -> dict:
    z=frame[~frame.date.dt.year.isin(excluded_years)].sort_values("date").copy()
    values=STARTING_CAPITAL*np.cumprod(1+z.daily_return_pct.fillna(0).to_numpy(float)/100)
    running=np.maximum.accumulate(np.r_[STARTING_CAPITAL,values])[1:]
    mdd=float(np.min(values/running-1)*100)
    coverage=sum(max((g.date.iloc[-1]-g.date.iloc[0]).days/365.25,1/252)
                 for _,g in z.groupby(z.date.dt.year))
    final=float(values[-1]);cagr=((final/STARTING_CAPITAL)**(1/coverage)-1)*100
    return {"final_nav":final,"cagr_pct":cagr,"max_dd_pct":mdd,
            "calmar":cagr/abs(mdd) if mdd else np.nan,
            "years_included":int(z.date.dt.year.nunique()),"risk_metrics_valid":True}


def annual_returns(frame:pd.DataFrame) -> pd.DataFrame:
    rows=[]
    for year,g in frame.groupby(frame.date.dt.year):
        ret=(np.prod(1+g.sort_values("date").daily_return_pct.fillna(0).to_numpy(float)/100)-1)*100
        rows.append({"year":int(year),"return_pct":ret})
    return pd.DataFrame(rows)


def prepare_fast_candidates() -> pd.DataFrame:
    d=pd.read_parquet(RESULTS/"best5_candidates_enriched.parquet")
    d=d[d.code.isin(STRATEGIES)&~d.ticker.eq("MNST")].copy()
    for c in ("entry_date","exit_date"):d[c]=pd.to_datetime(d[c]).dt.tz_localize(None).dt.normalize()
    d=d[d.entry_date.between(START,END)&d.exit_date.notna()].copy()
    d["strength_score"]=d.groupby(["code","entry_date"])["selection_score"].rank(pct=True)
    d["atr_score"]=d.groupby(["code","entry_date"])["atr_pct"].rank(pct=True)
    vol_pct=d.groupby(["code","entry_date"])["vol_ratio"].rank(pct=True)
    rmse=d.strength_score.where(vol_pct.fillna(0)<.90,-1.0)
    d["current_score"]=np.select(
        [d.code.isin(["S8","S3"]),d.code.eq("S13"),d.code.eq("RMSE2")],
        [d.atr_score,d.strength_score,rmse],default=d.strength_score)
    d["selection_score"]=d.current_score
    d["return_pct"]=d.return_pct.astype(float)-.20
    return d


def ticker_contribution() -> pd.DataFrame:
    use=["strategy","rotation","stop","date","action","ticker","notional","return_pct"]
    t=pd.read_csv(RESULTS/"rotation_stop_trades.csv",usecols=use,low_memory=False,parse_dates=["date"])
    x=t[(t.strategy=="S8")&(t.rotation=="no_rotation")&(t.stop=="natural_only")&
        (t.action=="exit")&t.date.between(START,END)].copy()
    r=x.return_pct.astype(float)/100;x["entry_notional"]=x.notional.astype(float)/(1+r)
    x["pnl"]=x.notional.astype(float)-x.entry_notional
    out=(x.groupby("ticker",as_index=False).agg(pnl=("pnl","sum"),exits=("ticker","size"),
         mean_return_pct=("return_pct","mean")).sort_values(["pnl","ticker"],ascending=[False,True]))
    out["rank"]=np.arange(1,len(out)+1)
    return out


def expectancy_row(sample:str,strategy:str,values:pd.Series) -> dict:
    v=pd.to_numeric(values,errors="coerce").dropna();wins=v[v>0];loss=v[v<=0]
    return {"sample":sample,"strategy":strategy,"trades":len(v),
            "trades_per_year":len(v)/10.67,"mean_net_return_pct":v.mean(),
            "median_net_return_pct":v.median(),"win_rate_pct":100*(v>0).mean(),
            "p25_net_return_pct":v.quantile(.25),"p75_net_return_pct":v.quantile(.75),
            "avg_win_pct":wins.mean(),"avg_loss_pct":loss.mean(),
            "profit_factor":wins.sum()/abs(loss.sum()) if len(loss) else np.nan}


def run() -> None:
    nav=pd.read_csv(RESULTS/"rotation_stop_daily_nav.csv",
                    usecols=["strategy","rotation","stop","date","daily_return_pct"],
                    parse_dates=["date"],low_memory=False)
    nav=nav[(nav.strategy.isin(STRATEGIES))&(nav.rotation=="no_rotation")&
            (nav.stop=="natural_only")&nav.date.between(START,END)].copy()
    s8_years=annual_returns(nav[nav.strategy=="S8"]).sort_values("return_pct",ascending=False)
    s8_years.to_csv(RESULTS/"s8_concentration_s8_annual.csv",index=False,encoding="utf-8-sig")
    high_years=s8_years.year.astype(int).tolist();rows=[]
    for n in (0,1,2,3):
        excluded=set(high_years[:n]);tag="none" if not excluded else "|".join(map(str,sorted(excluded)))
        for strategy in STRATEGIES:
            rows.append({"stress_type":"exclude_s8_top_years","stress_count":n,
                         "stress_value":tag,"strategy":strategy,
                         **curve_from_returns(nav[nav.strategy==strategy],excluded),
                         "accepted":np.nan,"engine":"daily_mtm_exact_net"})

    candidates=prepare_fast_candidates();leaders_df=ticker_contribution()
    leaders_df.to_csv(RESULTS/"s8_concentration_ticker_contribution.csv",index=False,encoding="utf-8-sig")
    leaders=leaders_df.ticker.astype(str).tolist()
    for n in (0,1,3,5,10):
        excluded=set(leaders[:n]);tag="none" if not excluded else "|".join(leaders[:n])
        for strategy in STRATEGIES:
            group=candidates[(candidates.code==strategy)&~candidates.ticker.isin(excluded)]
            z=fast_sim(group,CAP[strategy],POSITION[strategy],"score_desc")
            rows.append({"stress_type":"exclude_s8_top_tickers","stress_count":n,
                         "stress_value":tag,"strategy":strategy,"final_nav":z["final"],
                         "cagr_pct":z["cagr_pct"],"max_dd_pct":np.nan,"calmar":np.nan,
                         "years_included":11,"risk_metrics_valid":False,"accepted":z["accepted"],
                         "engine":"realized_exit_fast_net_approx"})

    expectancy=[]
    trades=pd.read_csv(RESULTS/"rotation_stop_trades.csv",low_memory=False,parse_dates=["date"])
    exits=trades[(trades.strategy.isin(STRATEGIES))&(trades.rotation=="no_rotation")&
                 (trades.stop=="natural_only")&(trades.action=="exit")&
                 trades.date.between(START,END)].copy()
    exits["net_return_pct"]=exits.return_pct.astype(float)-.1-.1*(1+exits.return_pct.astype(float)/100)
    for strategy in STRATEGIES:
        expectancy.append(expectancy_row("accepted_current_portfolio",strategy,
                          exits.loc[exits.strategy==strategy,"net_return_pct"]))
        group=candidates[candidates.code==strategy]
        expectancy.append(expectancy_row("all_raw_signals",strategy,group.return_pct))
        accepted,_=replay(strategy,strategy,group,1,"natural_strength")
        expectancy.append(expectancy_row("single_slot_current_priority",strategy,
                          pd.Series([x["return_pct"] for x in accepted],dtype=float)))
    pd.DataFrame(expectancy).to_csv(RESULTS/"best5_trade_expectancy.csv",index=False,encoding="utf-8-sig")

    pd.DataFrame(rows).to_csv(RESULTS/"s8_concentration_vs_best5.csv",index=False,encoding="utf-8-sig")
    print(f"high years={high_years[:3]} top tickers={leaders[:10]}",flush=True)


if __name__=="__main__":run()
