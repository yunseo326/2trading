"""S8 reverse-design research engine.

This module deliberately lives beside, rather than inside, the production Best5
replay.  It rebuilds fills from daily OHLC data and supports four independent
research axes: exit geometry, persistent candidate pools, deterioration exits,
and holding replacement.  All close-derived decisions become executable on the
next open; ``close_ideal`` is retained only as an explicitly optimistic bound.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterable

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
PRICE_DIR = ROOT / "cache" / "prices_long"
CANDIDATES = RESULTS / "best5_candidates_enriched.parquet"
STARTING_CAPITAL = 100_000.0
ONE_WAY_COST = 0.001
EXCLUDED = {"MNST"}

FEATURES = (
    "AtrPct", "AtrChange5", "AtrChange10", "Ret5", "Ret20", "Ma20Gap",
    "Ma50Gap", "Drawdown20", "VolRatio", "DistHigh252",
)
FIXED_ANNUAL_METHODS = {
    "baseline": "현행 S8 · ATR%·4R·60일·무교체",
    "exit_3r_80d": "고정 3R·80일",
    "pool_3d_simple": "후보 3일 유지·단순점수",
    "rotate_pool3_h25": "후보 3일·교체 25%p",
    "state_atr10_down20_next_open_refill": "ATR10 -20%·다음 시가 청산",
    "state_atr_ema_next_open_refill": "ATR+EMA·다음 시가 청산",
}
WF_ANNUAL_METHODS = {
    "wf_baseline": "OOS 기준선",
    "wf_exit": "OOS 목표·기간 조정",
    "wf_selection": "OOS 후보선정",
    "wf_state": "OOS 상태청산",
    "wf_combined": "OOS 단순결합",
    "wf_ridge_combined": "OOS Ridge 결합",
    "wf_hist_combined": "OOS 비선형 결합",
}
_SIM_CACHE: dict[int, tuple[pd.DatetimeIndex, dict[str, dict[str, np.ndarray]]]] = {}
_BOOK_CACHE: dict[tuple[int,int,str],pd.DataFrame] = {}
_LEGACY_CACHE: dict[tuple[int,int],tuple[dict,list[pd.Timestamp]]] = {}


def ensure_local_runtime() -> None:
    """Make the repository's pinned binary wheels usable with bundled Python."""
    local = str(ROOT / ".runtime_pkgs")
    if local not in sys.path: sys.path.append(local)
    try:
        import pyarrow as pa
        if not getattr(pa, "_s8_compat", False):
            original = pa.unregister_extension_type
            def tolerant_unregister(name):
                try: return original(name)
                except pa.ArrowKeyError: return None
            pa.unregister_extension_type = tolerant_unregister
            pa._s8_compat = True
    except ImportError:
        pass


@dataclass(frozen=True)
class ExitRule:
    target_r: float = 4.0
    horizon: int = 60


@dataclass(frozen=True)
class RunConfig:
    name: str
    exit_rule: ExitRule = ExitRule()
    candidate_days: int = 1
    score_mode: str = "atr"  # atr | simple | ridge | hist
    rotate: bool = False
    rotation_hurdle: float = 0.0  # percentile points
    deterioration: str = "none"
    deterioration_fill: str = "next_open"  # next_open | close_ideal
    refill_after_deterioration: bool = False
    one_way_cost: float = ONE_WAY_COST
    legacy_paths: bool = False


def _clean_index(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy().sort_index()
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    return out[~out.index.duplicated(keep="last")]


def add_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Add close-known features.  A caller must shift one row for open decisions."""
    f = _clean_index(frame)
    c, h, l, v = (f[x].astype(float) for x in ("Close", "High", "Low", "Volume"))
    prev = c.shift()
    tr = pd.concat((h - l, (h - prev).abs(), (l - prev).abs()), axis=1).max(axis=1)
    atr = tr.rolling(14, min_periods=14).mean()
    f["AtrPct"] = atr / c * 100
    f["AtrChange5"] = f.AtrPct.pct_change(5)
    f["AtrChange10"] = f.AtrPct.pct_change(10)
    f["Ret5"] = c.pct_change(5)
    f["Ret20"] = c.pct_change(20)
    f["Ma20Gap"] = c / c.rolling(20).mean() - 1
    f["Ma50Gap"] = c / c.rolling(50).mean() - 1
    f["Drawdown20"] = c / c.rolling(20).max() - 1
    f["VolRatio"] = v / v.rolling(20).mean()
    f["DistHigh252"] = c / h.rolling(252).max() - 1
    f["Ema20"] = c.ewm(span=20, adjust=False, min_periods=20).mean()
    return f


def load_prices(tickers: Iterable[str], price_dir: Path = PRICE_DIR) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    for ticker in sorted(set(map(str, tickers)) - EXCLUDED):
        path = price_dir / f"{ticker.replace('/', '_')}_1d_max.parquet"
        if path.exists():
            out[ticker] = add_features(pd.read_parquet(path))
    return out


def load_s8(path: Path = CANDIDATES) -> pd.DataFrame:
    d = pd.read_parquet(path)
    d = d[(d.code == "S8") & ~d.ticker.astype(str).isin(EXCLUDED)].copy()
    for col in ("event_date", "entry_date", "exit_date"):
        d[col] = pd.to_datetime(d[col]).dt.tz_localize(None).dt.normalize()
    d = d.dropna(subset=["ticker", "entry_date"])
    return d.sort_values(["entry_date", "atr_pct", "ticker"], ascending=[True, False, True],kind="mergesort")


def _calendar(prices: dict[str, pd.DataFrame]) -> pd.DatetimeIndex:
    dates: set[pd.Timestamp] = set()
    for f in prices.values():
        dates.update(f.index)
    return pd.DatetimeIndex(sorted(dates))


def _simulation_access(prices: dict[str,pd.DataFrame]):
    key=id(prices)
    if key in _SIM_CACHE:return _SIM_CACHE[key]
    access={}
    for ticker,f in prices.items():
        access[ticker]={"days":f.index.to_numpy(dtype="datetime64[ns]").astype(np.int64),
                        "features":f[list(FEATURES)].to_numpy(float),
                        **{c:f[c].to_numpy(float) for c in ("Open","High","Low","Close")}}
    item=(_calendar(prices),access);_SIM_CACHE[key]=item;return item


def _prefilter_candidates(candidates:pd.DataFrame,prices:dict[str,pd.DataFrame],
                          scorer:PercentileScorer | None,mode:str)->pd.DataFrame:
    key=(id(candidates),id(scorer),mode)
    if key in _BOOK_CACHE:return _BOOK_CACHE[key]
    d=candidates.reset_index(drop=True).copy();x=np.full((len(d),len(FEATURES)),np.nan)
    for ticker,ix in d.groupby("ticker",sort=False).groups.items():
        f=prices.get(str(ticker))
        if f is None:continue
        loc=f.index.get_indexer(pd.DatetimeIndex(d.loc[ix,"entry_date"]))-1
        good=loc>=0
        if good.any():x[np.asarray(ix)[good]]=f[list(FEATURES)].to_numpy(float)[loc[good]]
    if mode=="atr":raw=d.atr_pct.to_numpy(float)
    elif mode=="simple":
        z=np.nan_to_num(x,nan=0.0,posinf=0.0,neginf=0.0)
        raw=.35*z[:,0]+8*z[:,4]+5*z[:,6]+.15*z[:,8]+4*z[:,9]
    else:
        clean=np.nan_to_num(x,nan=0.0,posinf=0.0,neginf=0.0)
        raw=scorer.model.predict(clean) if scorer is not None and scorer.model is not None else np.full(len(d),np.nan)
    if scorer is not None and scorer.reference is not None:
        score=np.searchsorted(scorer.reference,raw,side="right")/len(scorer.reference)
    else:score=raw
    d["intake_score"]=score
    d=d[np.isfinite(d.intake_score)].sort_values(["entry_date","intake_score","ticker"],
          ascending=[True,False,True],kind="mergesort")
    out=d.groupby("entry_date",sort=False,group_keys=False).head(20).copy()
    _BOOK_CACHE[key]=out
    return out


def _row(frame: pd.DataFrame, day: pd.Timestamp, prior: bool = False) -> pd.Series | None:
    loc = frame.index.searchsorted(day, side="left")
    if prior:
        loc -= 1
    elif loc >= len(frame) or frame.index[loc] != day:
        return None
    if loc < 0 or loc >= len(frame):
        return None
    return frame.iloc[loc]


def _feature_vector(frame: pd.DataFrame, day: pd.Timestamp, prior: bool = True) -> np.ndarray:
    r = _row(frame, day, prior=prior)
    if r is None:
        return np.full(len(FEATURES), np.nan)
    return np.asarray([pd.to_numeric(r.get(x), errors="coerce") for x in FEATURES], float)


def _simple_raw(x: np.ndarray) -> float:
    # Positive momentum/volatility and proximity to the high historically helped S8.
    if not np.isfinite(x[0]):
        return np.nan
    z = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
    return float(.35*z[0] + 8*z[4] + 5*z[6] + .15*z[8] + 4*z[9])


class PercentileScorer:
    """Comparable 0..1 scores, with optional fitted regressors."""
    def __init__(self, mode: str = "atr", model=None, reference: np.ndarray | None = None):
        self.mode, self.model = mode, model
        self.reference = np.sort(np.asarray(reference, float)) if reference is not None else None

    def raw(self, x: np.ndarray) -> float:
        if self.mode == "atr": return float(x[0])
        if self.mode == "simple": return _simple_raw(x)
        if self.model is None: return np.nan
        clean = np.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0)
        return float(self.model.predict(clean.reshape(1, -1))[0])

    def __call__(self, x: np.ndarray) -> float:
        raw = self.raw(x)
        if not np.isfinite(raw): return np.nan
        if self.reference is None or len(self.reference) == 0: return raw
        return float(np.searchsorted(self.reference, raw, side="right") / len(self.reference))

    def score_many(self,x:np.ndarray)->np.ndarray:
        if len(x)==0:return np.asarray([],float)
        if self.mode=="atr":raw=x[:,0].astype(float)
        elif self.mode=="simple":
            z=np.nan_to_num(x,nan=0.0,posinf=0.0,neginf=0.0)
            raw=.35*z[:,0]+8*z[:,4]+5*z[:,6]+.15*z[:,8]+4*z[:,9]
        elif self.model is not None:
            raw=self.model.predict(np.nan_to_num(x,nan=0.0,posinf=0.0,neginf=0.0))
        else:raw=np.full(len(x),np.nan)
        if self.reference is not None and len(self.reference):
            return np.searchsorted(self.reference,raw,side="right")/len(self.reference)
        return raw


def fit_scorers(x: np.ndarray, y: np.ndarray) -> dict[str, PercentileScorer]:
    """Fit interpretable and nonlinear expected-return comparators."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    good = np.isfinite(y) & np.isfinite(x).any(axis=1)
    xx = np.nan_to_num(x[good], nan=0.0, posinf=0.0, neginf=0.0)
    yy = np.clip(y[good], -50, 100)
    models = {
        "ridge": make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(xx, yy),
        "hist": HistGradientBoostingRegressor(max_iter=120, max_leaf_nodes=15,
                                               learning_rate=.05, l2_regularization=2,
                                               random_state=20260907).fit(xx, yy),
    }
    out = {}
    for mode in ("atr", "simple"):
        raw = np.asarray([v[0] if mode == "atr" else _simple_raw(v) for v in x[good]])
        out[mode] = PercentileScorer(mode, reference=raw[np.isfinite(raw)])
    for mode, model in models.items():
        pred = model.predict(xx)
        out[mode] = PercentileScorer(mode, model, pred)
    return out


def _risk(entry: float, atr_pct: float) -> float:
    return entry * max(.025, 2.5 * atr_pct / 100.0)


def replay_trade(frame: pd.DataFrame, entry_day: pd.Timestamp, rule: ExitRule,
                 one_way_cost: float = 0.0) -> dict | None:
    """Independent S8 trade path from an actual selected open."""
    loc = frame.index.get_indexer([entry_day])[0]
    if loc < 1: return None
    prior, entry = frame.iloc[loc-1], frame.iloc[loc]
    px = float(entry.Open); atr_pct = float(prior.AtrPct)
    if not np.isfinite(px) or px <= 0 or not np.isfinite(atr_pct): return None
    risk = _risk(px, atr_pct); stop = px-risk; target = px+rule.target_r*risk
    end = min(loc + rule.horizon - 1, len(frame)-1)
    peak, trough = px, px
    for j in range(loc, end+1):
        r = frame.iloc[j]; peak = max(peak, float(r.High)); trough = min(trough, float(r.Low))
        if float(r.Low) <= stop:
            fill = min(float(r.Open), stop); reason = "stop"; exit_loc = j; break
        if float(r.High) >= target:
            fill = max(float(r.Open), target); reason = "target"; exit_loc = j; break
    else:
        exit_loc, fill, reason = end, float(frame.iloc[end].Close), "horizon"
    gross = fill/px-1
    return {"entry_date": entry_day, "exit_date": frame.index[exit_loc], "entry_price": px,
            "exit_price": fill, "return_pct": (gross-2*one_way_cost)*100,
            "exit_reason": reason, "holding_bars": exit_loc-loc+1,
            "mfe_pct": (peak/px-1)*100, "mae_pct": (trough/px-1)*100,
            "risk": risk, "stop": stop, "target": target}


def candidate_labels(candidates: pd.DataFrame, prices: dict[str, pd.DataFrame],
                     rule: ExitRule = ExitRule()) -> pd.DataFrame:
    """Signal-time training table; labels are resolved trade outcomes."""
    rows = []
    for ticker, group in candidates.groupby("ticker", sort=False):
        ticker=str(ticker);f=prices.get(ticker)
        if f is None:continue
        locs=f.index.get_indexer(pd.DatetimeIndex(group.entry_date))
        op=f.Open.to_numpy(float);hi=f.High.to_numpy(float);lo=f.Low.to_numpy(float);cl=f.Close.to_numpy(float)
        feat=f[list(FEATURES)].to_numpy(float)
        for tr,loc in zip(group.itertuples(index=False),locs):
            if loc<1:continue
            px=float(op[loc]);atr=float(feat[loc-1,0])
            if not np.isfinite(px) or px<=0 or not np.isfinite(atr):continue
            risk=_risk(px,atr);stop=px-risk;target=px+rule.target_r*risk
            end=min(loc+rule.horizon,len(f));ls=lo[loc:end];hs=hi[loc:end]
            stop_ix=np.flatnonzero(ls<=stop);target_ix=np.flatnonzero(hs>=target)
            si=int(stop_ix[0]) if len(stop_ix) else rule.horizon+1
            ti=int(target_ix[0]) if len(target_ix) else rule.horizon+1
            if si<=ti and si<len(ls):j=loc+si;fill=min(op[j],stop);reason="stop"
            elif ti<len(hs):j=loc+ti;fill=max(op[j],target);reason="target"
            else:j=end-1;fill=cl[j];reason="horizon"
            x=feat[loc-1]
            rows.append({"ticker":ticker,"signal_date":tr.event_date,"entry_date":tr.entry_date,
                         **{k:x[i] for i,k in enumerate(FEATURES)},"exit_date":f.index[j],
                         "entry_price":px,"exit_price":float(fill),"return_pct":(fill/px-1)*100,
                         "exit_reason":reason,"holding_bars":j-loc+1,
                         "mfe_pct":(np.nanmax(hi[loc:j+1])/px-1)*100,
                         "mae_pct":(np.nanmin(lo[loc:j+1])/px-1)*100,
                         "risk":risk,"stop":stop,"target":target})
    return pd.DataFrame(rows)


def attach_state_forward_labels(states: pd.DataFrame,
                                prices: dict[str, pd.DataFrame], horizon: int = 20) -> pd.DataFrame:
    """Label holding-day landmarks without using the labels as decision features."""
    if states.empty: return states
    out = states.copy(); values=[]; resolution=[]
    for r in out.itertuples(index=False):
        f=prices[str(r.ticker)]; loc=f.index.get_indexer([pd.Timestamp(r.date)])[0]
        j=min(loc+horizon,len(f)-1) if loc>=0 else -1
        if loc<0 or j<=loc:
            values.append(np.nan);resolution.append(pd.NaT)
        else:
            values.append((float(f.Close.iloc[j])/float(r.close)-1)*100)
            resolution.append(f.index[j])
    out["continue_20d_pct"]=values;out["label_resolution_date"]=resolution
    return out


def _future_open_return(frame: pd.DataFrame, day: pd.Timestamp, horizon: int = 20) -> float:
    loc=frame.index.get_indexer([day])[0]
    if loc<0:return np.nan
    end=min(loc+horizon-1,len(frame)-1);op=float(frame.Open.iloc[loc])
    return (float(frame.Close.iloc[end])/op-1)*100 if op>0 else np.nan


def deterioration_signal(kind: str, x: np.ndarray, entry_atr: float,
                         close: float, entry: float, peak: float, age: int,
                         scorer: PercentileScorer | None = None) -> bool:
    if kind == "none": return False
    if kind == "atr5_down10": return np.isfinite(x[1]) and x[1] <= -.10
    if kind == "atr10_down20": return np.isfinite(x[2]) and x[2] <= -.20
    if kind == "below_ema20": return np.isfinite(x[5]) and x[5] < 0
    if kind == "atr_ema": return np.isfinite(x[2]) and x[2] <= -.15 and x[5] < 0
    if kind in {"ridge", "hist"}:
        return age >= 5 and scorer is not None and scorer(x) <= .35
    raise ValueError(f"unknown deterioration rule: {kind}")


def simulate(candidates: pd.DataFrame, prices: dict[str, pd.DataFrame], config: RunConfig,
             scorer: PercentileScorer | None = None,
             state_scorer: PercentileScorer | None = None, capture: bool = False,
             start: pd.Timestamp | None = None, end: pd.Timestamp | None = None,
             starting_capital: float = STARTING_CAPITAL,
             exit_rule_by_year: dict[int, ExitRule] | None = None,
             ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Daily MTM portfolio replay with persistent candidates and replacement."""
    full_calendar,access = _simulation_access(prices)
    calendar = full_calendar
    effective_start=pd.Timestamp(start) if start is not None else pd.Timestamp(candidates.entry_date.min())
    if end is not None:effective_end=pd.Timestamp(end)
    elif "exit_date" in candidates:effective_end=pd.Timestamp(candidates.exit_date.max())
    else:effective_end=calendar.max()
    calendar=calendar[(calendar>=effective_start)&(calendar<=effective_end)]
    if not len(calendar): return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    cal_pos = {d: i for i, d in enumerate(calendar)}
    d = (_prefilter_candidates(candidates,prices,scorer,config.score_mode)
         if not config.legacy_paths else candidates)
    d = d[d.entry_date.isin(calendar)].copy()
    by_day = {day: g for day, g in d.groupby("entry_date", sort=True)}
    cash = float(starting_capital); cost = 0.0; seq = 0
    positions: dict[int, dict] = {}; active: dict[str, dict] = {}
    nav_rows, ledger, states = [], [], []
    blocked_refills = 0

    def aloc(ticker:str,day:pd.Timestamp,prior:bool=False)->int:
        a=access[ticker]["days"];key=np.datetime64(day,"ns").astype(np.int64)
        j=int(np.searchsorted(a,key,side="left"))-(1 if prior else 0)
        if not prior and (j>=len(a) or a[j]!=key):return -1
        return j if 0<=j<len(a) else -1

    def avec(ticker:str,day:pd.Timestamp,prior:bool=True)->np.ndarray:
        j=aloc(ticker,day,prior)
        return access[ticker]["features"][j] if j>=0 else np.full(len(FEATURES),np.nan)

    def mark(p: dict, day: pd.Timestamp, col: str) -> float:
        j=aloc(p["ticker"],day)
        return float(access[p["ticker"]][col][j])*p["scale"] if j>=0 else float(p["last"])

    def close_pos(pid: int, day: pd.Timestamp, fill: float, reason: str, paired: str = ""):
        nonlocal cash, cost, blocked_refills
        p = positions.pop(pid); notional = p["qty"]*fill; fee = notional*config.one_way_cost
        cash += notional; cost += fee
        ledger.append({"date": day, "action": "exit", "reason": reason,
                       "ticker": p["ticker"], "paired_ticker": paired, "price": fill,
                       "notional": notional, "return_pct": (fill/p["entry"]-1)*100,
                       "holding_bars": p["age"], "cost": fee})
        if reason.startswith("deterioration") and not config.refill_after_deterioration:
            blocked_refills += 1

    def enter(item: dict, day: pd.Timestamp, budget: float, action: str, paired: str = "") -> bool:
        nonlocal cash, cost, seq
        ticker = item["ticker"];j=aloc(ticker,day);pj=aloc(ticker,day,True)
        if j<0 or pj<0:return False
        cache_open=float(access[ticker]["Open"][j]);atr=float(access[ticker]["features"][pj,0])
        original = day==item["eligible"] and np.isfinite(item.get("entry_price",np.nan)) \
                   and np.isfinite(item.get("stop_price",np.nan))
        if original:
            px=float(item["entry_price"]);risk=px-float(item["stop_price"]);scale=px/cache_open
        else:
            px=cache_open;risk=_risk(px,atr);scale=1.0
        if not np.isfinite(px) or px <= 0 or not np.isfinite(atr) or risk<=0 or cash+1e-8 < budget: return False
        entry_rule = (exit_rule_by_year or {}).get(int(day.year), config.exit_rule)
        fee = budget*config.one_way_cost
        cash -= budget; cost += fee; seq += 1
        positions[seq] = {"ticker": ticker, "entry_day": day, "entry": px,
                          "qty": budget/px, "risk": risk, "stop": px-risk,
                          "target": px+entry_rule.target_r*risk,
                          "target_r": entry_rule.target_r, "horizon": entry_rule.horizon,
                          "age": 0,
                          "peak": px, "last": px, "entry_atr": atr, "pending": False,
                          "scale":scale,"legacy_exit_date":item.get("exit_date"),
                          "legacy_exit_price":item.get("exit_price"),
                          "legacy_exit_reason":item.get("exit_reason")}
        active.pop(ticker, None)
        ledger.append({"date": day, "action": action, "reason": "signal",
                       "ticker": ticker, "paired_ticker": paired, "price": px,
                       "notional": budget, "return_pct": np.nan, "holding_bars": 0, "cost": fee,
                       "target_r": entry_rule.target_r, "horizon": entry_rule.horizon})
        return True

    for day in calendar:
        day_i = cal_pos[day]
        # Close-confirmed deterioration signals execute first at the next open.
        for pid, p in list(positions.items()):
            j=aloc(p["ticker"],day)
            if j<0: continue
            open_mark=float(access[p["ticker"]]["Open"][j])*p["scale"]
            if p["pending"]:
                close_pos(pid, day, open_mark, "deterioration_next_open"); continue
            if config.legacy_paths: continue
            if open_mark <= p["stop"]:
                close_pos(pid, day, open_mark, "stop_gap"); continue
            if open_mark >= p["target"]:
                close_pos(pid, day, open_mark, "target_gap")

        # Add/refresh signals. candidate_days counts eligible open sessions.
        today = by_day.get(day)
        # A genuinely new signal releases cash-only slots; stale pool entries do not.
        if today is not None and blocked_refills:
            blocked_refills = 0
        if today is not None:
            incoming=[]
            if config.legacy_paths and config.score_mode=="atr":
                incoming=[(float(tr.atr_pct),str(tr.ticker),tr)
                          for tr in today.head(20).itertuples(index=False)]
            elif "intake_score" in today:
                incoming=[(float(tr.intake_score),str(tr.ticker),tr)
                          for tr in today.itertuples(index=False)]
            else:
                for tr in today.itertuples(index=False):
                    ticker=str(tr.ticker)
                    x=avec(ticker,day,True) if ticker in prices else np.full(len(FEATURES),np.nan)
                    if config.score_mode=="atr" and config.candidate_days==1:
                        score=(scorer or PercentileScorer("atr"))(np.r_[float(tr.atr_pct),x[1:]])
                    else:score=(scorer or PercentileScorer(config.score_mode))(x)
                    if np.isfinite(score):incoming.append((score,ticker,tr))
            # Preserve the established recommendation breadth: only the daily top 20
            # become actionable candidates; persistence then lets those recommendations
            # compete with later days rather than admitting the whole raw signal universe.
            incoming=sorted(incoming,key=lambda z:(-z[0],z[1]))[:20]
            for _,ticker,tr in incoming:
                ticker = str(tr.ticker)
                if ticker not in prices or any(p["ticker"] == ticker for p in positions.values()): continue
                if ticker in active and active[ticker].get("eligible")==day:
                    continue  # keep the highest-ranked same-day signal
                entry_ref=float(getattr(tr,"entry_price",np.nan))
                exit_ref=float(getattr(tr,"exit_price",np.nan))
                ret_ref=float(getattr(tr,"return_pct",np.nan))
                if not np.isfinite(exit_ref) and np.isfinite(entry_ref) and np.isfinite(ret_ref):
                    exit_ref=entry_ref*(1+ret_ref/100)
                active[ticker] = {"ticker": ticker, "signal_date": tr.event_date,
                                  "eligible": day, "expires": day_i+config.candidate_days-1,
                                  "entry_price":entry_ref,
                                  "stop_price":float(getattr(tr,"stop_price",np.nan)),
                                  "signal_atr":float(getattr(tr,"atr_pct",np.nan)),
                                  "exit_date":getattr(tr,"exit_date",pd.NaT),
                                  "exit_price":exit_ref,
                                  "exit_reason":str(getattr(tr,"exit_reason",""))}
        active = {t:v for t,v in active.items() if v["expires"] >= day_i and
                  not any(p["ticker"] == t for p in positions.values())}

        def scored_items() -> list[tuple[float, str, dict]]:
            vals=[];items=list(active.items());xs=[]
            for t,item in items:
                x=avec(t,day,True).copy()
                if config.score_mode=="atr" and config.candidate_days==1:x[0]=item["signal_atr"]
                xs.append(x)
            ss=(scorer or PercentileScorer(config.score_mode)).score_many(np.asarray(xs,float))
            for (t,item),s in zip(items,ss):
                if np.isfinite(s):vals.append((float(s),t,item))
            return sorted(vals, key=lambda z: (-z[0], z[1]))

        market_open = sum(p["qty"]*mark(p, day, "Open") for p in positions.values())
        budget = (cash+market_open)*.10
        queue = scored_items()
        while queue:
            cand_score, ticker, item = queue.pop(0)
            if ticker not in active: continue
            effective_cap = 10 if config.refill_after_deterioration else max(0,10-blocked_refills)
            if len(positions) < effective_cap:
                if enter(item, day, min(budget, cash), "entry"): continue
                break
            if not config.rotate: break
            holdings=[];hold_items=list(positions.items())
            hxs=np.asarray([avec(p["ticker"],day,True) for _,p in hold_items],float)
            hss=(scorer or PercentileScorer(config.score_mode)).score_many(hxs)
            for (pid,p),s in zip(hold_items,hss):
                if np.isfinite(s):holdings.append((float(s),pid,p))
            if not holdings: break
            weak_score, weak_pid, weak = min(holdings, key=lambda z: (z[0], z[2]["ticker"]))
            chosen = cand_score-weak_score >= config.rotation_hurdle
            ledger.append({"date":day,"action":"comparison","reason":"rotation_candidate",
                           "ticker":weak["ticker"],"paired_ticker":ticker,"price":np.nan,
                           "notional":np.nan,"return_pct":np.nan,"holding_bars":weak["age"],"cost":0.0,
                           "holding_score":weak_score,"candidate_score":cand_score,"selected":chosen,
                           "holding_forward20_pct":_future_open_return(prices[weak["ticker"]],day),
                           "candidate_forward20_pct":_future_open_return(prices[ticker],day)})
            if not chosen: break
            weak_open = mark(weak, day, "Open")
            projected = cash+weak["qty"]*weak_open
            if projected+1e-8 < budget: break
            old = weak["ticker"]; close_pos(weak_pid, day, weak_open, "rotation", ticker)
            enter(item, day, min(budget, cash), "rotation_entry", old)

        # Intraday stop/target, horizon, and close-state decisions.
        for pid, p in list(positions.items()):
            j=aloc(p["ticker"],day)
            if j<0: continue
            a=access[p["ticker"]]
            lo,hi,op,cl=(float(a[c][j])*p["scale"] for c in ("Low","High","Open","Close"))
            if config.legacy_paths:
                if pd.Timestamp(p["legacy_exit_date"])==day:
                    close_pos(pid,day,float(p["legacy_exit_price"]),str(p["legacy_exit_reason"]))
                continue
            if lo <= p["stop"]:
                close_pos(pid, day, min(op, p["stop"]), "stop"); continue
            if hi >= p["target"]:
                close_pos(pid, day, max(op, p["target"]), "target"); continue
            p["age"] += 1; p["peak"] = max(p["peak"], hi); p["last"] = cl
            if p["age"] >= p.get("horizon", config.exit_rule.horizon):
                close_pos(pid, day, cl, "horizon"); continue
            x = avec(p["ticker"],day,False)
            if capture:
                states.append({"date": day, "ticker": p["ticker"], "age": p["age"],
                               "entry_price": p["entry"], "close": cl,
                               "unrealized_r": (cl-p["entry"])/p["risk"],
                               "peak_drawdown": cl/p["peak"]-1,
                               **{k:x[i] for i,k in enumerate(FEATURES)}})
            if deterioration_signal(config.deterioration, x, p["entry_atr"], cl,
                                     p["entry"], p["peak"], p["age"], state_scorer or scorer):
                if config.deterioration_fill == "close_ideal":
                    close_pos(pid, day, cl, "deterioration_close_ideal")
                else:
                    p["pending"] = True

        market_close = sum(p["qty"]*mark(p, day, "Close") for p in positions.values())
        nav = max(0.0, cash+market_close-cost)
        prior_nav = nav_rows[-1]["nav"] if nav_rows else starting_capital
        nav_rows.append({"date": day, "cash": cash, "market_value": market_close,
                         "nav": nav, "daily_return_pct": (nav/prior_nav-1)*100 if prior_nav else 0,
                         "open_count": len(positions), "active_candidates": len(active),
                         "cumulative_cost": cost})
    return pd.DataFrame(nav_rows), pd.DataFrame(ledger), pd.DataFrame(states)


def simulate_legacy_baseline(candidates:pd.DataFrame,prices:dict[str,pd.DataFrame],
                             config:RunConfig,capture:bool=False):
    """Authoritative parity path for the already-published no-rotation baseline."""
    from backtest_atr_rotation import RotationPolicy,simulate_rotation,build_price_access,build_calendar
    cache_key=(id(candidates),id(prices))
    if cache_key not in _LEGACY_CACHE:
        _LEGACY_CACHE[cache_key]=(build_price_access(prices),build_calendar(candidates,prices))
    price_access,calendar_days=_LEGACY_CACHE[cache_key]
    eq,log,_=simulate_rotation(candidates,prices,RotationPolicy("baseline","baseline"),
                               strategy="S8",period="full_2010_2026",
                               one_way_cost=config.one_way_cost,starting_capital=STARTING_CAPITAL,
                               candidate_total=len(candidates),price_access=price_access,
                               calendar_days=calendar_days)
    if not eq.empty:eq["active_candidates"]=0;eq["cumulative_cost"]=0.0
    if not log.empty:
        log=log.rename(columns={"realised_return_pct":"return_pct"})
        log["action"]=log.action.map(lambda x:"entry" if "entry" in str(x) else "exit")
        log["holding_bars"]=np.nan
    if not capture:return eq,log,pd.DataFrame()
    states=[];opened={}
    source={(str(r.ticker),pd.Timestamp(r.entry_date),round(float(r.entry_price),6)):r
            for r in candidates.itertuples(index=False)}
    for r in log.itertuples(index=False):
        ticker=str(r.ticker);day=pd.Timestamp(r.date)
        if r.action=="entry":
            src=source.get((ticker,day,round(float(r.price),6)))
            risk=float(r.price)-float(src.stop_price) if src is not None else np.nan
            opened[ticker]={"day":day,"entry":float(r.price),"risk":risk}
        elif ticker in opened:
            p=opened.pop(ticker);f=prices[ticker];segment=f[(f.index>=p["day"])&(f.index<day)]
            peak=p["entry"]
            for age,(date,row) in enumerate(segment.iterrows(),1):
                scale=p["entry"]/float(f.at[p["day"],"Open"]);cl=float(row.Close)*scale
                peak=max(peak,float(row.High)*scale);x=row[list(FEATURES)].to_numpy(float)
                states.append({"date":date,"ticker":ticker,"age":age,"entry_price":p["entry"],
                               "close":cl,"unrealized_r":((cl-p["entry"])/p["risk"] if p["risk"]>0 else np.nan),
                               "peak_drawdown":cl/peak-1,**{k:x[i] for i,k in enumerate(FEATURES)}})
    return eq,log,pd.DataFrame(states)


def summarize(nav: pd.DataFrame, ledger: pd.DataFrame, config: RunConfig) -> dict:
    if nav.empty: return {"config": config.name}
    values = nav.nav.to_numpy(float); running = np.maximum.accumulate(values)
    mdd = float(np.min(values/running-1)*100)
    years = max((nav.date.iloc[-1]-nav.date.iloc[0]).days/365.25, 1/365.25)
    final = float(values[-1]); cagr = (final/STARTING_CAPITAL)**(1/years)-1 if final > 0 else -1
    exits = ledger[ledger.action == "exit"] if not ledger.empty else ledger
    return {"config": config.name, "target_r": config.exit_rule.target_r,
            "horizon": config.exit_rule.horizon, "candidate_days": config.candidate_days,
            "score_mode": config.score_mode, "rotate": config.rotate,
            "rotation_hurdle": config.rotation_hurdle,
            "deterioration": config.deterioration, "fill": config.deterioration_fill,
            "cost": config.one_way_cost, "final_capital": final, "cagr_pct": cagr*100,
            "max_dd_pct": mdd, "calmar": cagr*100/abs(mdd) if mdd else np.nan,
            "trades": int(len(exits)), "rotations": int((exits.reason == "rotation").sum()) if len(exits) else 0,
            "deterioration_exits": int(exits.reason.astype(str).str.startswith("deterioration").sum()) if len(exits) else 0,
            "max_positions": int(nav.open_count.max()), "min_cash": float(nav.cash.min()),
            "total_cost": float(ledger.cost.fillna(0).sum()) if not ledger.empty and "cost" in ledger else 0.0}


def experiment_configs() -> list[RunConfig]:
    base = RunConfig("baseline",legacy_paths=True)
    out = [base]
    out += [replace(base, name=f"exit_{r}r_{h}d", exit_rule=ExitRule(r,h),
                    legacy_paths=False) for r in (2,3,4,5,6) for h in (20,40,60,80,120)]
    out += [replace(base, name=f"pool_{n}d_{s}", candidate_days=n, score_mode=s,
                    legacy_paths=False) for n in (1,3,5,10) for s in ("atr","simple")]
    out += [replace(base, name=f"state_{k}_{fill}_{'refill' if refill else 'cash'}",
                   deterioration=k, deterioration_fill=fill,
                   refill_after_deterioration=refill,legacy_paths=False)
            for k in ("atr5_down10","atr10_down20","below_ema20","atr_ema")
            for fill in ("next_open","close_ideal") for refill in (False,True)]
    out += [replace(base, name=f"rotate_pool{n}_h{int(h*100)}", candidate_days=n,
                   rotate=True, rotation_hurdle=h)
            for n in (1,3,5,10) for h in (0,.10,.25)]
    out=[replace(x,legacy_paths=False) if x.name.startswith("rotate_") else x for x in out]
    return out


def robust_pick(annual: pd.DataFrame, names: list[str], before_year: int) -> str:
    z=annual[(annual.config.isin(names)) & (annual.year<before_year)]
    rows=[]
    for name,g in z.groupby("config"):
        vals=g.calmar.replace([np.inf,-np.inf],np.nan).dropna()
        if len(vals): rows.append((float(vals.median()-.25*(vals.quantile(.75)-vals.quantile(.25))),name))
    return max(rows)[1] if rows else names[0]


def _wf_configs(exploratory_annual: pd.DataFrame, year: int) -> tuple[list[RunConfig],dict]:
    """Freeze a compact test slate using only years before ``year``."""
    known={c.name:c for c in experiment_configs()}
    exit_names=[n for n in known if n.startswith("exit_")]
    selection_names=[n for n in known if n.startswith("pool_") or n.startswith("rotate_pool")]
    state_names=[n for n in known if n.startswith("state_") and "_next_open_" in n]
    picked_exit=robust_pick(exploratory_annual,exit_names,year)
    picked_selection=robust_pick(exploratory_annual,selection_names,year)
    picked_state=robust_pick(exploratory_annual,state_names,year)
    exit_rule=known[picked_exit].exit_rule
    selection=known[picked_selection]
    state=known[picked_state]

    def cfg(name:str, score_mode:str|None=None, deterioration:str|None=None,
            fill:str|None=None, refill:bool|None=None) -> RunConfig:
        return RunConfig(
            name=name,exit_rule=exit_rule,candidate_days=selection.candidate_days,
            score_mode=score_mode or selection.score_mode,rotate=selection.rotate,
            rotation_hurdle=selection.rotation_hurdle,
            deterioration=state.deterioration if deterioration is None else deterioration,
            deterioration_fill=state.deterioration_fill if fill is None else fill,
            refill_after_deterioration=(state.refill_after_deterioration if refill is None else refill),
        )

    configs=[
        RunConfig("wf_baseline"),
        RunConfig("wf_exit",exit_rule=exit_rule),
        RunConfig("wf_selection",exit_rule=exit_rule,candidate_days=selection.candidate_days,
                  score_mode=selection.score_mode,rotate=selection.rotate,
                  rotation_hurdle=selection.rotation_hurdle),
        RunConfig("wf_state",exit_rule=exit_rule,deterioration=state.deterioration,
                  deterioration_fill=state.deterioration_fill,
                  refill_after_deterioration=state.refill_after_deterioration),
        cfg("wf_combined"),
        cfg("wf_ridge_selection",score_mode="ridge",deterioration="none",refill=False),
        cfg("wf_hist_selection",score_mode="hist",deterioration="none",refill=False),
        cfg("wf_ridge_state",score_mode=selection.score_mode,deterioration="ridge"),
        cfg("wf_hist_state",score_mode=selection.score_mode,deterioration="hist"),
        cfg("wf_ridge_combined",score_mode="ridge",deterioration="ridge"),
        cfg("wf_hist_combined",score_mode="hist",deterioration="hist"),
        cfg("wf_close_ideal_reference",fill="close_ideal"),
    ]
    choice={"test_year":year,"training_through":year-1,"exit_rule":picked_exit,
            "selection_rule":picked_selection,"state_rule":picked_state,
            "eligible_result_roles":"wf_baseline|wf_exit|wf_selection|wf_state|wf_combined|"
                                    "wf_ridge_selection|wf_hist_selection|wf_ridge_state|"
                                    "wf_hist_state|wf_ridge_combined|wf_hist_combined",
            "reference_only_role":"wf_close_ideal_reference"}
    return configs,choice


def stitch_walk_forward(navs:pd.DataFrame,metrics:pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Compound independent calendar-year test returns into one OOS path per role."""
    paths=[];rows=[]
    for name,g in navs.sort_values(["config","date"]).groupby("config",sort=False):
        g=g.copy();rets=g.daily_return_pct.fillna(0).to_numpy(float)/100
        g["nav"] = STARTING_CAPITAL*np.cumprod(1+rets)
        g["stitched_oos"] = True
        paths.append(g)
        values=g.nav.to_numpy(float);running=np.maximum.accumulate(values)
        mdd=float(np.min(values/running-1)*100)
        years=max((pd.Timestamp(g.date.iloc[-1])-pd.Timestamp(g.date.iloc[0])).days/365.25,1/365.25)
        cagr=((float(values[-1])/STARTING_CAPITAL)**(1/years)-1)*100
        m=metrics[metrics.config==name]
        rows.append({"config":name,"start":g.date.iloc[0],"end":g.date.iloc[-1],
                     "test_years":int(g.test_year.nunique()),"final_capital":float(values[-1]),
                     "cagr_pct":cagr,"max_dd_pct":mdd,
                     "calmar":cagr/abs(mdd) if mdd else np.nan,
                     "trades":int(m.trades.fillna(0).sum()),
                     "rotations":int(m.rotations.fillna(0).sum()),
                     "deterioration_exits":int(m.deterioration_exits.fillna(0).sum())})
    return pd.concat(paths,ignore_index=True),pd.DataFrame(rows)


def walk_forward_cost_sensitivity(candidates:pd.DataFrame,prices:dict[str,pd.DataFrame],
                                  labels:pd.DataFrame,
                                  exploratory_annual:pd.DataFrame) -> pd.DataFrame:
    """Re-run the predeclared exit-only OOS role at three one-way cost levels."""
    navs=[];metrics=[]
    for year in range(2016,2027):
        cutoff=pd.Timestamp(f"{year}-01-01");end=pd.Timestamp(f"{year}-12-31")
        train=labels[pd.to_datetime(labels.exit_date)<cutoff]
        scorers=fit_scorers(train[list(FEATURES)].to_numpy(float),train.return_pct.to_numpy(float))
        sample=candidates[(candidates.entry_date>=cutoff)&
                          (candidates.entry_date<pd.Timestamp(f"{year+1}-01-01"))]
        configs,_=_wf_configs(exploratory_annual,year)
        base=next(c for c in configs if c.name=="wf_exit")
        for fee in (0.0,.001,.002):
            cfg=replace(base,name=f"wf_exit_cost{fee:.3f}",one_way_cost=fee)
            nav,log,_=simulate(sample,prices,cfg,scorers["atr"],None,False,cutoff,end)
            row=summarize(nav,log,cfg);row["test_year"]=year;metrics.append(row)
            navs.append(nav.assign(test_year=year,config=cfg.name))
    _,summary=stitch_walk_forward(pd.concat(navs,ignore_index=True),pd.DataFrame(metrics))
    summary["one_way_cost"]=[float(str(x).rsplit("cost",1)[1]) for x in summary.config]
    return summary.sort_values("one_way_cost")


def write_baseline_parity(summary:pd.DataFrame) -> pd.DataFrame:
    """Document exact agreement with the authoritative published S8 baseline."""
    source=RESULTS/"atr_rotation_summary.csv";rows=[]
    if source.exists() and "baseline" in set(summary.config):
        old=pd.read_csv(source)
        old=old[(old.strategy=="S8")&(old.period=="full_2010_2026")&
                (old.policy=="baseline_no_rotation")&(old.cost_mode=="net")]
        if len(old):
            new=summary[summary.config=="baseline"].iloc[0];ref=old.iloc[0]
            for metric,new_col,old_col in (("final_capital","final_capital","final_nav"),
                                           ("cagr_pct","cagr_pct","cagr_pct"),
                                           ("max_dd_pct","max_dd_pct","max_dd_pct"),
                                           ("entries","trades","n_entries")):
                a=float(new[new_col]);b=float(ref[old_col])
                rows.append({"metric":metric,"reverse_design":a,"authoritative":b,
                             "absolute_difference":abs(a-b),
                             "match":bool(abs(a-b)<=1e-8)})
    out=pd.DataFrame(rows)
    out.to_csv(RESULTS/"s8_reverse_baseline_parity.csv",index=False,encoding="utf-8-sig")
    return out


def walk_forward(candidates: pd.DataFrame, prices: dict[str,pd.DataFrame],
                 labels: pd.DataFrame, states: pd.DataFrame,
                 exploratory_annual: pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    """Purged expanding-year replay. Models see only outcomes resolved before test year."""
    selections=[];metrics=[];navs=[]
    for year in range(2016,2027):
        cutoff=pd.Timestamp(f"{year}-01-01")
        train=labels[pd.to_datetime(labels.exit_date)<cutoff]
        x=train[list(FEATURES)].to_numpy(float);y=train.return_pct.to_numpy(float)
        scorers=fit_scorers(x,y)
        st=states[pd.to_datetime(states.label_resolution_date)<cutoff].dropna(subset=["continue_20d_pct"])
        state_scorers=fit_scorers(st[list(FEATURES)].to_numpy(float),st.continue_20d_pct.to_numpy(float)) if len(st)>100 else scorers
        year_configs,choice=_wf_configs(exploratory_annual,year)
        sample=candidates[(candidates.entry_date>=cutoff)&(candidates.entry_date<pd.Timestamp(f"{year+1}-01-01"))]
        for cfg in year_configs:
            nav,log,_=simulate(sample,prices,cfg,scorers[cfg.score_mode],
                               state_scorers.get(cfg.deterioration),False,cutoff,pd.Timestamp(f"{year}-12-31"))
            row=summarize(nav,log,cfg);row["test_year"]=year;metrics.append(row)
            navs.append(nav.assign(test_year=year,config=cfg.name))
        selections.append(choice)
        pd.DataFrame(metrics).to_csv(RESULTS/"s8_reverse_walkforward_metrics.checkpoint.csv",index=False,encoding="utf-8-sig")
        print(f"[walk-forward {year}] trained through {year-1}: "
              f"{choice['exit_rule']} + {choice['selection_rule']} + {choice['state_rule']}",flush=True)
    raw_nav=pd.concat(navs,ignore_index=True)
    stitched,summary=stitch_walk_forward(raw_nav,pd.DataFrame(metrics))
    return pd.DataFrame(metrics),pd.DataFrame(selections),stitched,summary


def annual_metrics(nav: pd.DataFrame) -> pd.DataFrame:
    rows=[]
    for year,g in nav.groupby(nav.date.dt.year):
        v=g.nav.to_numpy(float); start=float(v[0]); end=float(v[-1]); run=np.maximum.accumulate(v)
        ratio=np.divide(v,run,out=np.zeros_like(v),where=run>0)
        mdd=float(np.min(ratio-1)*100); ret=(end/start-1)*100 if start>0 else -100.0
        rows.append({"year":int(year),"cagr_pct":ret,"max_dd_pct":mdd,
                     "calmar":ret/abs(mdd) if mdd else np.nan})
    return pd.DataFrame(rows)


def annual_return_comparison(annual:pd.DataFrame,wf_metrics:pd.DataFrame|None=None) -> pd.DataFrame:
    """Long-form annual return table used by both CSV and the HTML report."""
    rows=[]
    for cfg,label in FIXED_ANNUAL_METHODS.items():
        for r in annual[annual.config==cfg].itertuples(index=False):
            rows.append({"scope":"fixed_full_period_exploratory","year":int(r.year),
                         "config":cfg,"method":label,"return_pct":float(r.cagr_pct),
                         "partial_year":int(r.year)==2026})
    if wf_metrics is not None and len(wf_metrics):
        for cfg,label in WF_ANNUAL_METHODS.items():
            for r in wf_metrics[wf_metrics.config==cfg].itertuples(index=False):
                actual=(float(r.final_capital)/STARTING_CAPITAL-1)*100
                rows.append({"scope":"expanding_oos","year":int(r.test_year),
                             "config":cfg,"method":label,"return_pct":actual,
                             "partial_year":int(r.test_year)==2026})
    return pd.DataFrame(rows)


def _annual_wide_html(comparison:pd.DataFrame,scope:str) -> str:
    z=comparison[comparison.scope==scope]
    if z.empty:return "<p>미실행</p>"
    p=z.pivot(index="year",columns="method",values="return_pct").reset_index()
    p["year"]=p.year.astype(str)+np.where(p.year.astype(int).eq(2026)," (부분)","")
    for col in p.columns[1:]:p[col]=p[col].map(lambda x:"–" if pd.isna(x) else f"{x:+.2f}%")
    p.columns.name=None
    return p.to_html(index=False,classes="data annual",border=0,escape=False)


def render_report(summary: pd.DataFrame, annual: pd.DataFrame,
                  wf_summary:pd.DataFrame|None=None,
                  selections:pd.DataFrame|None=None,
                  costs:pd.DataFrame|None=None,
                  wf_metrics:pd.DataFrame|None=None) -> str:
    from report_design import CSS, FONTS
    best = summary.sort_values(["calmar","cagr_pct"], ascending=False).head(20)
    table = best.round(3).to_html(index=False, classes="data", border=0)
    years = annual.merge(summary[["config","candidate_days","score_mode","rotate","deterioration"]], on="config")
    stable = years.groupby("config").agg(years=("year","nunique"), median_calmar=("calmar","median"),
                                          min_return=("cagr_pct","min"), median_return=("cagr_pct","median")).reset_index()
    stable = stable.sort_values("median_calmar",ascending=False).head(20).round(3).to_html(index=False,classes="data",border=0)
    wf_show=wf_summary.sort_values(["calmar","cagr_pct"],ascending=False).copy() if wf_summary is not None else None
    if wf_show is not None:
        wf_show[wf_show.select_dtypes(include=[np.number]).columns]=wf_show.select_dtypes(include=[np.number]).round(3)
    wf_html=(wf_show
             .to_html(index=False,classes="data",border=0)) if wf_summary is not None and len(wf_summary) else "<p>미실행</p>"
    sel_html=(selections.to_html(index=False,classes="data",border=0)) if selections is not None and len(selections) else "<p>미실행</p>"
    cost_show=costs.copy() if costs is not None else None
    if cost_show is not None:
        cost_show[cost_show.select_dtypes(include=[np.number]).columns]=cost_show.select_dtypes(include=[np.number]).round(3)
    cost_html=(cost_show.to_html(index=False,classes="data",border=0)) if costs is not None and len(costs) else "<p>미실행</p>"
    annual_compare=annual_return_comparison(annual,wf_metrics)
    fixed_annual=_annual_wide_html(annual_compare,"fixed_full_period_exploratory")
    wf_annual=_annual_wide_html(annual_compare,"expanding_oos")
    current_s8='''<table class="data"><thead><tr><th>항목</th><th>현재 매매일지 적용 규칙</th></tr></thead><tbody>
<tr><td>신호</td><td>Larry Williams 변동성 돌파: 당일 종가 &gt; 당일 시가 + 전일 변동폭(고가−저가)의 50%</td></tr>
<tr><td>후보 선택</td><td>같은 진입일 신호를 14일 ATR% (= ATR/종가) 내림차순으로 정렬</td></tr>
<tr><td>진입</td><td>신호 다음 거래일 시가 · 최대 10종목 · 종목당 당시 자산의 10%</td></tr>
<tr><td>손절</td><td>신호일 종가 − max(2.5×ATR14, 신호일 종가의 2.5%)로 고정</td></tr>
<tr><td>목표</td><td>실제 진입가 + 4×(실제 진입가−고정 손절가), 즉 4R</td></tr>
<tr><td>기간</td><td>최대 60거래일, 만기일 종가 청산</td></tr>
<tr><td>충돌</td><td>같은 날 손절과 목표가가 모두 닿으면 보수적으로 손절 우선</td></tr>
<tr><td>후보 유지·교체</td><td>신호는 해당 진입일 하루만 유효 · 보유 10종목이 차면 이후 신호는 거절 · 기존 보유와 교체하지 않음</td></tr>
<tr><td>중복</td><td>S8 안에서는 보유 중인 동일 티커 추가 진입 금지, 청산 후 재진입 허용</td></tr>
</tbody></table>'''
    plain_guide='''<section class="plain-guide"><h2>먼저 읽는 쉬운 해설</h2>
<h3>이 연구에서 확인하려던 것</h3><p>현재 S8은 먼저 들어간 종목을 목표가·손절가·60거래일 만기까지 그대로 보유합니다. 보유 10자리가 차면 나중에 더 좋아 보이는 신호가 와도 사지 않습니다. 그래서 <b>목표가와 보유기간을 바꾸는 방법</b>, <b>신호를 며칠 살려 두고 경쟁시키는 방법</b>, <b>새 후보가 더 좋으면 기존 종목을 교체하는 방법</b>, <b>보유 중 상태가 나빠지면 먼저 파는 방법</b>을 나누어 시험했습니다.</p>
<div class="card-grid"><div class="card"><h3>목표·기간</h3><p>목표를 2R~6R, 최대 보유를 20~120거래일로 바꿨습니다.</p></div><div class="card"><h3>후보 유지</h3><p>하루만 유효한 신호를 3·5·10일까지 살려 이후 신호와 경쟁시켰습니다.</p></div><div class="card"><h3>교체</h3><p>새 후보 점수가 기존 보유보다 0·10·25%p 높을 때 바꾸는 방법을 시험했습니다.</p></div><div class="card"><h3>중도 매도</h3><p>ATR 감소, EMA20 이탈, Ridge·비선형 모델 판단으로 먼저 파는 방법을 시험했습니다.</p></div></div>
<h3>표의 숫자를 읽는 법</h3><ul><li><b>CAGR</b>은 전체 복리 성장을 1년 평균으로 바꾼 값입니다. 매년 똑같이 오른다는 뜻은 아닙니다.</li><li><b>MDD</b>는 이전 최고점에서 가장 크게 줄어든 폭입니다. MDD −40%라면 1억원이 한때 6천만원까지 줄 수 있었다는 뜻입니다.</li><li><b>Calmar</b>는 수익을 최대 하락으로 나눈 값입니다. 같은 위험이라면 높을수록 좋으며, 이 연구의 우선 판단 기준입니다.</li><li><b>R</b>은 진입가부터 손절가까지의 거리입니다. 손절 위험이 10달러면 4R 목표는 진입가보다 40달러 높은 가격입니다.</li></ul>
<h3>시험 문제를 미리 보지 않은 OOS 검사</h3><p>2020년을 평가할 때는 2019년까지의 결과로만 규칙을 정하고 2020년 결과는 선택에 쓰지 않았습니다. 이 과정을 2016~2026년에 반복했습니다. 따라서 아래 OOS 표가 실제 채택 판단의 중심이고, 전체기간 탐색표는 아이디어를 찾는 참고자료입니다.</p>
<h3>결과를 쉬운 말로 요약하면</h3><table class="data"><thead><tr><th>방법</th><th>CAGR</th><th>MDD</th><th>Calmar</th><th>해석</th></tr></thead><tbody><tr><td>현재 기준선</td><td>38.77%</td><td>−40.05%</td><td>0.968</td><td>현재 비교 기준</td></tr><tr><td>목표·기간 조정</td><td>43.24%</td><td>−40.92%</td><td>1.057</td><td>위험 증가가 작으면서 가장 좋은 위험 대비 결과</td></tr><tr><td>후보선정</td><td>43.95%</td><td>−43.16%</td><td>1.018</td><td>수익은 높지만 하락폭과 연도별 흔들림이 더 큼</td></tr><tr><td>상태청산</td><td>35.18%</td><td>−40.44%</td><td>0.870</td><td>좋은 종목도 너무 일찍 팔아 성과 악화</td></tr><tr><td>단순결합</td><td>34.91%</td><td>−47.71%</td><td>0.732</td><td>후보선정과 중도매도를 합쳐도 개선되지 않음</td></tr><tr><td>Ridge 결합</td><td>42.81%</td><td>−52.70%</td><td>0.812</td><td>수익은 유지됐지만 큰 하락 위험 증가</td></tr><tr><td>비선형 결합</td><td>28.53%</td><td>−64.11%</td><td>0.445</td><td>복잡한 모델이 시장 변화에 불안정</td></tr></tbody></table>
<h3>교체가 평균적으로 좋아 보였는데 왜 채택하지 않았나?</h3><p>교체 문턱을 넘은 1,446건 중 새 후보의 향후 20일 수익이 더 높았던 경우는 756건, 약 52.3%였습니다. 평균 수익은 새 후보 2.60%, 기존 보유 0.60%였지만 성공률이 압도적이지 않았고 교체 비용과 일부 큰 실패가 있었습니다. 그 결과 전체 포트폴리오의 최대 하락을 안정적으로 줄이지 못했습니다.</p>
<h3>ATR 감소나 EMA 이탈 때 팔면 왜 나빠졌나?</h3><p>S8은 여러 번의 작은 손실을 감수하고 일부 큰 상승 종목에서 4R 수익을 얻는 구조입니다. ATR 감소나 EMA 이탈만으로 일찍 팔면 잠깐 흔들린 뒤 다시 크게 오르는 종목까지 놓칠 수 있습니다. 실제 시험에서도 중도 매도가 늘면서 CAGR과 Calmar가 낮아졌습니다.</p>
<h3>현재 판단</h3><div class="note"><b>현재 S8은 그대로 유지합니다.</b> 목표가·보유기간 조정은 추가 검증 가치가 가장 높지만, 매년 선택값이 달라 하나의 고정 규칙이 아닙니다. 후보 유지·교체는 가능성은 있으나 아직 불안정하고, ATR·EMA 중도매도 및 Ridge·비선형 결합은 현재 자료로 채택하지 않습니다.</div></section>'''
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>S8 역설계 연구</title>{FONTS}<style>{CSS}.data{{font-size:12px}}.scroll{{overflow:auto}}.annual th:first-child,.annual td:first-child{{position:sticky;left:0;background:var(--surface);font-weight:700}}.plain-guide h3{{margin-top:28px}}.plain-guide li{{margin:7px 0;line-height:1.7}}</style></head><body><main><span class="eyebrow">S8 · PURGED WALK-FORWARD RESEARCH</span><h1>S8 역설계·상태청산·후보교체 연구</h1><p class="dek">기준선은 ATR% 순·4R 목표·60거래일·무교체입니다. 당일 종가 상태청산은 이상적 상한선이며 실제 판단은 다음 거래일 시가 결과를 사용합니다.</p><div class="note"><b>판독 순서:</b> 전체기간 표는 가설 탐색용입니다. 핵심 판단은 2016–2026 확장형 OOS 표입니다. 각 시험연도 설정은 그 이전 연도만으로 고정했고, close_ideal은 참고 상한선으로만 남겼습니다. 연도 경계에서는 각 OOS 폴드를 현금 100%로 다시 시작해 일별 수익률을 연결했습니다.</div><h2>현재 Best5 매매일지의 S8 전략</h2><p>아래 규칙이 현재 일일 매매일지와 보유 대시보드에서 S8에 적용되는 기준입니다. ATR%는 신호 자체가 아니라 같은 날 발생한 S8 후보 사이의 종목 선정 순위에 사용합니다.</p><div class="scroll">{current_s8}</div><div class="note"><b>비용 구분:</b> 일일 매매일지의 표시 수익률은 전략 경로의 원수익률입니다. 이 연구 보고서의 기준선·OOS 비교에는 편도 0.10% 비용을 적용했습니다.</div>{plain_guide}<h2>2016–2026 순수 OOS 누적 결과</h2><div class="scroll">{wf_html}</div><h2>OOS 방법별 연도 수익률</h2><p>각 연도 시작에 현금 100%로 재설정한 독립 OOS 폴드의 실제 연간 수익률입니다. 2026년은 확보 데이터까지만 반영한 부분 연도입니다.</p><div class="scroll">{wf_annual}</div><h2>고정 S8 방법별 연도 수익률 · 탐색용</h2><p>전기간 고정 규칙을 연도별로 잘라 비교한 진단표이므로 규칙 채택에는 OOS 표를 우선합니다.</p><div class="scroll">{fixed_annual}</div><h2>연도별 사전 선택 기록</h2><div class="scroll">{sel_html}</div><h2>OOS 목표·기간 전략의 비용 민감도</h2><div class="scroll">{cost_html}</div><h2>전체기간 상위 설정 · 탐색용</h2><div class="scroll">{table}</div><h2>연도별 안정성 · 탐색용</h2><div class="scroll">{stable}</div><footer>연구용 결과이며 과거 성과가 미래 수익을 보장하지 않습니다.</footer></main></body></html>'''


def run(limit_configs: int | None = None, skip_walk_forward: bool = False,
        rebuild_labels: bool = False,walk_forward_only:bool=False,
        walk_forward_cost_only:bool=False) -> None:
    ensure_local_runtime()
    RESULTS.mkdir(exist_ok=True); REPORTS.mkdir(exist_ok=True)
    candidates = load_s8(); prices = load_prices(candidates.ticker.unique())
    candidates = candidates[candidates.ticker.isin(prices)].copy()
    label_path=RESULTS/"s8_reverse_trade_paths.parquet"
    if label_path.exists() and not rebuild_labels:
        labels=pd.read_parquet(label_path)
    else:
        labels = candidate_labels(candidates, prices)
        labels.to_parquet(label_path, index=False)
    if walk_forward_cost_only:
        summary=pd.read_csv(RESULTS/"s8_reverse_summary.csv")
        annual=pd.read_csv(RESULTS/"s8_reverse_annual_metrics.csv")
        costs=walk_forward_cost_sensitivity(candidates,prices,labels,annual)
        costs.to_csv(RESULTS/"s8_reverse_walkforward_cost_sensitivity.csv",index=False,encoding="utf-8-sig")
        wfsummary=pd.read_csv(RESULTS/"s8_reverse_walkforward_summary.csv")
        selections=pd.read_csv(RESULTS/"s8_reverse_walkforward_selections.csv")
        wfmetrics=pd.read_csv(RESULTS/"s8_reverse_walkforward_metrics.csv")
        annual_return_comparison(annual,wfmetrics).to_csv(
            RESULTS/"s8_reverse_annual_return_comparison.csv",index=False,encoding="utf-8-sig")
        write_baseline_parity(summary)
        (REPORTS/"s8-reverse-design.html").write_text(
            render_report(summary,annual,wfsummary,selections,costs,wfmetrics),encoding="utf-8")
        return
    if walk_forward_only:
        summary=pd.read_csv(RESULTS/"s8_reverse_summary.csv")
        write_baseline_parity(summary)
        annual=pd.read_csv(RESULTS/"s8_reverse_annual_metrics.csv")
        states=pd.read_parquet(RESULTS/"s8_reverse_holding_states.parquet")
        wf,sel,wfnav,wfsummary=walk_forward(candidates,prices,labels,states,annual)
        wf.to_csv(RESULTS/"s8_reverse_walkforward_metrics.csv",index=False,encoding="utf-8-sig")
        sel.to_csv(RESULTS/"s8_reverse_walkforward_selections.csv",index=False,encoding="utf-8-sig")
        wfnav.to_csv(RESULTS/"s8_reverse_walkforward_nav.csv",index=False)
        wfsummary.to_csv(RESULTS/"s8_reverse_walkforward_summary.csv",index=False,encoding="utf-8-sig")
        annual_return_comparison(annual,wf).to_csv(
            RESULTS/"s8_reverse_annual_return_comparison.csv",index=False,encoding="utf-8-sig")
        cost_path=RESULTS/"s8_reverse_walkforward_cost_sensitivity.csv"
        costs=pd.read_csv(cost_path) if cost_path.exists() else None
        (REPORTS/"s8-reverse-design.html").write_text(
            render_report(summary,annual,wfsummary,sel,costs,wf),encoding="utf-8")
        return
    dev=labels[pd.to_datetime(labels.exit_date)<pd.Timestamp("2016-01-01")]
    scorers=fit_scorers(dev[list(FEATURES)].to_numpy(float),dev.return_pct.to_numpy(float))
    configs = experiment_configs()
    if limit_configs: configs = configs[:limit_configs]
    summaries=[]; annuals=[]; selected_nav=None; selected_ledger=None; states_out=None
    comparison_log=None
    for i,cfg in enumerate(configs,1):
        print(f"[{i}/{len(configs)}] {cfg.name}", flush=True)
        if cfg.legacy_paths:
            nav,ledger,states=simulate_legacy_baseline(candidates,prices,cfg,capture=cfg.name=="baseline")
        else:
            nav,ledger,states=simulate(candidates,prices,cfg,scorers[cfg.score_mode],
                                       capture=cfg.name=="baseline")
        summaries.append(summarize(nav,ledger,cfg))
        a=annual_metrics(nav);a["config"]=cfg.name;annuals.append(a)
        pd.DataFrame(summaries).to_csv(RESULTS/"s8_reverse_summary.checkpoint.csv",index=False,encoding="utf-8-sig")
        if cfg.name=="baseline": selected_nav,selected_ledger,states_out=nav,ledger,states
        if cfg.name=="rotate_pool5_h10": comparison_log=ledger[ledger.action=="comparison"].copy()
    summary=pd.DataFrame(summaries);annual=pd.concat(annuals,ignore_index=True)
    summary.to_csv(RESULTS/"s8_reverse_summary.csv",index=False,encoding="utf-8-sig")
    write_baseline_parity(summary)
    annual.to_csv(RESULTS/"s8_reverse_annual_metrics.csv",index=False,encoding="utf-8-sig")
    if selected_nav is not None:
        selected_nav.to_csv(RESULTS/"s8_reverse_baseline_daily_nav.csv",index=False)
        selected_ledger.to_csv(RESULTS/"s8_reverse_baseline_trades.csv",index=False,encoding="utf-8-sig")
        states_out=attach_state_forward_labels(states_out,prices)
        states_out.to_parquet(RESULTS/"s8_reverse_holding_states.parquet",index=False)
    if comparison_log is not None:
        comparison_log.to_csv(RESULTS/"s8_reverse_rotation_counterfactuals.csv",index=False,encoding="utf-8-sig")
    # Cost sensitivity keeps paths and decisions consistent within each cost run.
    viable=summary[summary.fill!="close_ideal"].sort_values(["calmar","cagr_pct"],ascending=False)
    best_name=str(viable.iloc[0].config);best_cfg=next(c for c in configs if c.name==best_name)
    costs=[]
    for fee in (0.0,.001,.002):
        cfg=replace(best_cfg,name=f"{best_name}_cost{fee:.3f}",one_way_cost=fee)
        if cfg.legacy_paths:nav,log,_=simulate_legacy_baseline(candidates,prices,cfg)
        else:nav,log,_=simulate(candidates,prices,cfg,scorers[cfg.score_mode])
        costs.append(summarize(nav,log,cfg))
    costs=pd.DataFrame(costs)
    costs.to_csv(RESULTS/"s8_reverse_cost_sensitivity.csv",index=False,encoding="utf-8-sig")
    wfsummary=None;sel=None;wfmetrics=None
    if not skip_walk_forward and limit_configs is None:
        wf,sel,wfnav,wfsummary=walk_forward(candidates,prices,labels,states_out,annual)
        wf.to_csv(RESULTS/"s8_reverse_walkforward_metrics.csv",index=False,encoding="utf-8-sig")
        sel.to_csv(RESULTS/"s8_reverse_walkforward_selections.csv",index=False,encoding="utf-8-sig")
        wfnav.to_csv(RESULTS/"s8_reverse_walkforward_nav.csv",index=False)
        wfsummary.to_csv(RESULTS/"s8_reverse_walkforward_summary.csv",index=False,encoding="utf-8-sig")
        wfmetrics=wf
        annual_return_comparison(annual,wfmetrics).to_csv(
            RESULTS/"s8_reverse_annual_return_comparison.csv",index=False,encoding="utf-8-sig")
    elif (RESULTS/"s8_reverse_walkforward_metrics.csv").exists():
        wfmetrics=pd.read_csv(RESULTS/"s8_reverse_walkforward_metrics.csv")
        wfsummary=pd.read_csv(RESULTS/"s8_reverse_walkforward_summary.csv")
        sel=pd.read_csv(RESULTS/"s8_reverse_walkforward_selections.csv")
    report_cost_path=RESULTS/"s8_reverse_walkforward_cost_sensitivity.csv"
    report_costs=pd.read_csv(report_cost_path) if report_cost_path.exists() else None
    (REPORTS/"s8-reverse-design.html").write_text(
        render_report(summary,annual,wfsummary,sel,report_costs,wfmetrics),encoding="utf-8")
    print("wrote results/s8_reverse_* and reports/s8-reverse-design.html",flush=True)


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--limit-configs",type=int)
    p.add_argument("--skip-walk-forward",action="store_true")
    p.add_argument("--rebuild-labels",action="store_true")
    p.add_argument("--walk-forward-only",action="store_true")
    p.add_argument("--walk-forward-cost-only",action="store_true")
    args=p.parse_args();run(args.limit_configs,args.skip_walk_forward,args.rebuild_labels,
                            args.walk_forward_only,args.walk_forward_cost_only)


if __name__ == "__main__": main()
