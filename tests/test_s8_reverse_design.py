import numpy as np
import pandas as pd

from s8_reverse_design import (
    ExitRule, RunConfig, _wf_configs, add_features, replay_trade, simulate,
    annual_return_comparison, stitch_walk_forward,
)


def prices(values, start="2024-01-01"):
    idx=pd.bdate_range(start,periods=len(values));c=np.asarray(values,float)
    f=pd.DataFrame({"Open":c,"High":c+1,"Low":c-1,"Close":c,"Volume":1000.0},index=idx)
    f=add_features(f)
    # Synthetic fixtures need deterministic warm features.
    for col in ("AtrPct","AtrChange5","AtrChange10","Ret5","Ret20","Ma20Gap","Ma50Gap","Drawdown20","VolRatio","DistHigh252"):
        f[col]=2.0 if col=="AtrPct" else 0.0
    return f


def candidates(rows):
    d=pd.DataFrame(rows,columns=["ticker","event_date","entry_date","atr_pct"])
    d["event_date"]=pd.to_datetime(d.event_date);d["entry_date"]=pd.to_datetime(d.entry_date)
    return d


def test_replay_trade_stop_wins_same_bar():
    f=prices([100]*20)
    day=f.index[2];f.loc[day,"Low"]=90;f.loc[day,"High"]=120
    out=replay_trade(f,day,ExitRule(2,5))
    assert out["exit_reason"]=="stop"


def test_candidate_persists_and_uses_later_open():
    pa=prices([100]*25);pb=prices([100]*25)
    day0,day1=pa.index[2],pa.index[3]
    d=candidates([("A",pa.index[1],day0,2), ("B",pb.index[2],day1,3)])
    cfg=RunConfig("pool",candidate_days=3)
    nav,log,_=simulate(d,{"A":pa,"B":pb},cfg,starting_capital=1000)
    entries=log[log.action=="entry"]
    assert set(entries.ticker)=={"A","B"}
    assert nav.active_candidates.max()>=0


def test_expired_candidate_is_not_entered_later():
    frames={f"T{i}":prices([100]*25) for i in range(11)}
    day=next(iter(frames.values())).index[2]
    d=candidates([(t,day-pd.offsets.BDay(1),day,2+i/10) for i,t in enumerate(frames)])
    cfg=RunConfig("one",candidate_days=1)
    _,log,_=simulate(d,frames,cfg,starting_capital=1000)
    assert len(log[log.action=="entry"])==10


def test_rotation_respects_cash_positions_and_no_duplicates():
    frames={"A":prices([100]*30),"B":prices([100]*30)}
    frames["A"]["AtrPct"]=1;frames["B"]["AtrPct"]=5
    d0=frames["A"].index[2];d1=frames["A"].index[3]
    d=candidates([("A",frames["A"].index[1],d0,1),("B",d0,d1,5)])
    cfg=RunConfig("rot",candidate_days=1,rotate=True,rotation_hurdle=0)
    nav,log,_=simulate(d,frames,cfg,starting_capital=100)
    assert nav.open_count.max()<=10
    assert nav.cash.min()>=-1e-8


def test_next_open_deterioration_is_delayed_one_session():
    f=prices([100]*30);f["AtrChange5"]=0.0
    entry=f.index[2];trigger=f.index[4];f.loc[trigger,"AtrChange5"]=-.2
    d=candidates([("A",f.index[1],entry,2)])
    cfg=RunConfig("state",deterioration="atr5_down10",deterioration_fill="next_open")
    _,log,_=simulate(d,{"A":f},cfg,starting_capital=1000)
    ex=log[log.action=="exit"].iloc[0]
    assert ex.date==f.index[5]
    assert ex.reason=="deterioration_next_open"


def test_walk_forward_selection_cannot_see_test_or_future_years():
    names=["exit_2r_20d","exit_4r_60d","pool_1d_atr","pool_5d_simple",
           "state_atr5_down10_next_open_cash","state_below_ema20_next_open_refill"]
    rows=[]
    for year in (2014,2015,2016,2017):
        for name in names:
            rows.append({"year":year,"config":name,"calmar":1.0})
    annual=pd.DataFrame(rows)
    before=_wf_configs(annual,2016)[1]
    annual.loc[annual.year>=2016,"calmar"]=9999
    annual.loc[(annual.year>=2016)&annual.config.str.contains("2r|1d_atr|atr5"),"calmar"]=-9999
    after=_wf_configs(annual,2016)[1]
    assert before==after


def test_stitch_walk_forward_compounds_years_instead_of_resetting():
    navs=pd.DataFrame({"date":pd.to_datetime(["2020-01-02","2021-01-04"]),
                       "daily_return_pct":[10.0,10.0],"test_year":[2020,2021],
                       "config":["x","x"],"nav":[110000,110000]})
    metrics=pd.DataFrame({"config":["x","x"],"trades":[1,2],"rotations":[0,1],
                          "deterioration_exits":[0,0]})
    stitched,summary=stitch_walk_forward(navs,metrics)
    assert np.isclose(stitched.nav.iloc[-1],121000)
    assert summary.trades.iloc[0]==3


def test_annual_comparison_uses_actual_oos_fold_return():
    annual=pd.DataFrame({"config":["baseline"],"year":[2020],"cagr_pct":[12.0]})
    wf=pd.DataFrame({"config":["wf_baseline"],"test_year":[2020],
                     "final_capital":[110000.0],"cagr_pct":[99.0]})
    out=annual_return_comparison(annual,wf)
    assert out.loc[out.scope.eq("fixed_full_period_exploratory"),"return_pct"].iloc[0]==12
    assert np.isclose(out.loc[out.scope.eq("expanding_oos"),"return_pct"].iloc[0],10)


def test_entry_keeps_old_exit_rule_across_year_boundary():
    idx=pd.bdate_range("2024-12-20",periods=30)
    f=prices([100]*30,start="2024-12-20")
    f.index=idx
    entry_2024=idx[5]
    entry_2025=idx[10]
    d=candidates([
        ("A",idx[4],entry_2024,2.0),
        ("B",idx[9],entry_2025,2.0),
    ])
    schedule={2024:ExitRule(2,7),2025:ExitRule(6,20)}
    _,log,_=simulate(d,{"A":f.copy(),"B":f.copy()},RunConfig("sticky"),
                     starting_capital=1000,exit_rule_by_year=schedule)
    entries=log[log.action.eq("entry")].set_index("ticker")
    assert entries.loc["A","target_r"]==2
    assert entries.loc["A","horizon"]==7
    assert entries.loc["B","target_r"]==6
    assert entries.loc["B","horizon"]==20
    a_exit=log[(log.action.eq("exit"))&log.ticker.eq("A")].iloc[0]
    assert a_exit.reason=="horizon"
    assert a_exit.date.year==2025
