"""Meaningful regression tests for causal as-of exits and shared replay parity."""
import unittest
import numpy as np
import pandas as pd
from portfolio_backtest import PortfolioPolicy, simulate_portfolio
from best5_runtime import check_continuity
import backtest_top5_channel_combinations as sigmod
from unittest.mock import patch
from data_fetch import completed_daily_rows,latest_market_date


class AsOfTests(unittest.TestCase):
    def prices(self):
        dates=pd.bdate_range('2026-01-05',periods=65)
        return pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.,'Volume':1000.},index=dates)

    def trade(self,ticker,p,entry=1,exit=10,**extra):
        return dict(ticker=ticker,event_date=p.index[0],entry_date=p.index[entry],exit_date=p.index[exit],
                    entry_price=100.,exit_price=100.,return_pct=0.,dev_pct=0.,selection_score=1.,
                    exit_reason='horizon',exit_timing='close',data_truncated=False,**extra)

    def test_data_end_keeps_capital_in_position(self):
        p=self.prices();a=self.trade('A',p,exit=10);a['data_truncated']=True
        b=self.trade('B',p,entry=10,exit=10)
        accepted=[]
        equity,summary=simulate_portfolio(pd.DataFrame([a,b]),PortfolioPolicy('t',1,1.,'fifo'),
            unique_ticker=True,price_data={'A':p,'B':p},as_of=p.index[10],accepted_sink=accepted)
        self.assertEqual([x['ticker'] for x in accepted],['A'])
        self.assertTrue(accepted[0]['open_at_end'])
        self.assertTrue(pd.isna(accepted[0]['exit_date']))
        self.assertEqual(equity.iloc[-1].cash,0.)

    def test_exact_maturity_exits_but_not_before_open_orders(self):
        p=self.prices();a=self.trade('A',p,exit=10);b=self.trade('B',p,entry=10,exit=11)
        accepted=[]
        equity,_=simulate_portfolio(pd.DataFrame([a,b]),PortfolioPolicy('t',1,1.,'fifo'),
            unique_ticker=True,price_data={'A':p,'B':p},as_of=p.index[10],accepted_sink=accepted)
        self.assertFalse(accepted[0]['open_at_end'])
        self.assertEqual([x['ticker'] for x in accepted],['A'])
        self.assertEqual(equity.iloc[-1].open_count,0)

    def test_open_exit_funds_same_day_entry(self):
        p=self.prices();a=self.trade('A',p,exit=10);a.update(exit_reason='reversion',exit_timing='open')
        b=self.trade('B',p,entry=10,exit=11);accepted=[]
        simulate_portfolio(pd.DataFrame([a,b]),PortfolioPolicy('t',1,1.,'fifo'),unique_ticker=True,
            price_data={'A':p,'B':p},as_of=p.index[10],accepted_sink=accepted)
        self.assertEqual([x['ticker'] for x in accepted],['A','B'])
        self.assertTrue(accepted[1]['open_at_end'])

    def test_prefix_asof_matches_long_input(self):
        p=self.prices();full=self.trade('A',p,exit=20)
        cut=dict(full,exit_date=p.index[10],data_truncated=True,exit_price=100.)
        aa=[];bb=[]
        args=dict(policy=PortfolioPolicy('t',1,1.,'fifo'),unique_ticker=True,price_data={'A':p},as_of=p.index[10])
        ea,_=simulate_portfolio(pd.DataFrame([full]),accepted_sink=aa,**args)
        eb,_=simulate_portfolio(pd.DataFrame([cut]),accepted_sink=bb,**args)
        np.testing.assert_allclose(ea.nav,eb.nav)
        self.assertTrue(aa[0]['open_at_end'] and bb[0]['open_at_end'])

    def test_standalone_true_maturity_distinct_from_truncation(self):
        p=self.prices();s=pd.DataFrame({'S8':False,'atr':1.,'s3_box_bottom':90.},index=p.index)
        s.iloc[0,s.columns.get_loc('S8')]=True
        old=sigmod.START;sigmod.START=p.index[0]
        try:
            a=sigmod.standalone_trades('A',p.iloc[:61],s.iloc[:61],'S8')[0]
            b=sigmod.standalone_trades('A',p.iloc[:60],s.iloc[:60],'S8')[0]
        finally: sigmod.START=old
        self.assertFalse(a['data_truncated']);self.assertTrue(b['data_truncated'])

    def test_continuity_rejects_disappearing_order(self):
        x=dict(strategy='S8',ticker='A',event_date='2026-01-05',entry_date='2026-01-06',
               entry_price=100.,quantity=10.,allocation=1000.,open_at_end=True)
        self.assertEqual(check_continuity([x],[x],'2026-01-07'),[])
        self.assertTrue(check_continuity([x],[],'2026-01-07'))

    def test_valid_ohlc_intraday_bar_is_not_a_completed_session(self):
        p=self.prices().iloc[:2]
        now=pd.Timestamp('2026-01-06 12:00',tz='America/New_York')
        self.assertEqual(completed_daily_rows(p,now).index.max(),p.index[0])
        self.assertEqual(completed_daily_rows(p,now+pd.Timedelta(hours=5)).index.max(),p.index[1])

    def test_stale_first_reference_does_not_regress_market_date(self):
        p=self.prices().iloc[:2]
        with patch('data_fetch.yf.download',side_effect=[p.iloc[:1],p,p.iloc[:1]]):
            self.assertEqual(latest_market_date(attempts=1),p.index[1])


if __name__=='__main__': unittest.main()
