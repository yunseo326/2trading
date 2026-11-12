"""가격부터 최신 ATR Best5 GitHub Pages까지 증분 또는 전체 갱신."""
import argparse
import csv
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess,sys
from datetime import datetime
import pandas as pd
from data_fetch import latest_market_date
from features.fundamentals import load_earnings_dates
from universe import load_sp500_universe
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")
ROOT=Path(__file__).parent;PY=Path(sys.executable);PUBLIC=ROOT.parent / 'breakout-report'
REPORT=ROOT/'reports'/'best5-daily-dashboard.html';HOLDINGS=ROOT/'results'/'best5_daily_holdings.csv'
RECOMMENDATION_REPORT=ROOT/'reports'/'best5_recommendation_manager.html'
RECOMMENDATIONS=ROOT/'results'/'best5_recommendations_last7d.csv'
TRADE_REPORT=ROOT/'reports'/'best5-daily-trades.html'
DAILY_EVENTS=ROOT/'results'/'events_1d_daily.parquet'
DAILY_FEATURES=ROOT/'results'/'features_1d_daily.parquet'
STATE_PATH=ROOT/'results'/'daily_update_state.json'
PRICE_CACHE=ROOT/'cache'/'prices'
PRICE_QUALITY=ROOT/'results'/'daily_price_quality.json'
ORDER=['S8','RMSE2','S3','S13']
PIPELINE_FILES=(
 ROOT/'config.py',ROOT/'build_events.py',ROOT/'events'/'channel.py',ROOT/'events'/'labels.py',
 ROOT/'build_features.py',ROOT/'features'/'technical.py',ROOT/'features'/'patterns.py',
 ROOT/'features'/'fundamentals.py',ROOT/'data_fetch.py',ROOT/'universe.py',
 ROOT/'backtest_channel_events.py',ROOT/'daily_one_click.py',
)
DASHBOARD_FILES=(ROOT/'best5_runtime.py',ROOT/'best5_runtime.json',ROOT/'portfolio_backtest.py',
 ROOT/'backtest_top5_channel_combinations.py',ROOT/'best5_dashboard.py',ROOT/'compare_best5_reset.py',
 ROOT/'build_daily_best5_dashboard.py',ROOT/'build_best5_recommendation_manager.py',
 ROOT/'build_best5_daily_trades.py',ROOT/'publish_report.py')

def dashboard_fingerprint():
 h=hashlib.sha256()
 for path in DASHBOARD_FILES:h.update(path.name.encode());h.update(path.read_bytes())
 return h.hexdigest()
def run(*args):
 print('\n[RUN]',' '.join(map(str,args)),flush=True);subprocess.run([str(PY),*map(str,args)],cwd=ROOT,check=True)
def validate_dashboard(expected_date=None):
 html=REPORT.read_text(encoding='utf-8')
 required=['누적 운용 현재 보유 포지션','다음 거래일 시가 대기 후보','최근 6개월 매매 내역','초기화·전략 성과 비교','60거래일 만기','목표 도달률']
 missing=[x for x in required if x not in html]
 if missing:raise SystemExit(f'Dashboard validation failed; missing: {missing}')
 with HOLDINGS.open(encoding='utf-8-sig',newline='') as f:codes=[r['strategy'] for r in csv.DictReader(f)]
 seen=[]
 for code in codes:
  if code not in seen:seen.append(code)
 expected=[x for x in ORDER if x in seen]
 if seen!=expected:raise SystemExit(f'Strategy order validation failed: {seen} != {expected}')
 if expected_date is not None:
  match=re.search(r'<script id="payload" type="application/json">(.*?)</script>',html,re.S)
  payload=json.loads(match.group(1)) if match else {}
  actual=payload.get('as_of')
  wanted=pd.Timestamp(expected_date).date().isoformat()
  if actual!=wanted:raise SystemExit(f'Dashboard date validation failed: {actual} != {wanted}')
 check=json.loads((ROOT/'results/best5_dashboard_validation.json').read_text(encoding='utf-8'))
 if check['nav_error']>1e-5:raise SystemExit('Dashboard validation failed: NAV mismatch.')
 print(f'[CHECK] Dashboard validated | {len(codes)} holdings | strategy order: {" > ".join(seen)}',flush=True)

def validate_trade_report(expected_date=None):
 def payload(path):
  m=re.search(r'<script id="payload" type="application/json">(.*?)</script>',path.read_text(encoding='utf-8'),re.S)
  if not m:raise SystemExit(f'Journal validation failed: missing payload in {path.name}.')
  return json.loads(m.group(1))
 dashboard=payload(REPORT);journal=payload(TRADE_REPORT)
 if journal['as_of']!=dashboard['as_of'] or journal['journal']!=dashboard['journal']:
  raise SystemExit('Journal validation failed: snapshot differs from the daily dashboard.')
 if expected_date is not None and journal['as_of']!=pd.Timestamp(expected_date).date().isoformat():
  raise SystemExit('Journal validation failed: wrong market date.')
 print(f"[CHECK] Standalone journal validated | {len(journal['journal'])} trades | {journal['as_of']}",flush=True)

def validate_price_completeness(market_date,tickers=None,cache_dir=None,report_path=None,max_incomplete_ratio=.05):
 """가격 누락을 기록하고, 소수는 제외 허용하되 광범위한 장애만 중단한다."""
 market=pd.Timestamp(market_date).tz_localize(None).normalize()
 tickers=list(tickers) if tickers is not None else load_sp500_universe(prefer_cache=True)['ticker'].astype(str).tolist()
 cache_dir=Path(cache_dir) if cache_dir is not None else PRICE_CACHE
 report_path=Path(report_path) if report_path is not None else PRICE_QUALITY
 issues=[];latest_dates={}
 for ticker in tickers:
  path=cache_dir/f'{ticker}_1d_10y.parquet'
  try:
   frame=pd.read_parquet(path,columns=['Open','High','Low','Close']).dropna(subset=['Open','High','Low','Close'])
   if frame.empty:raise ValueError('no complete OHLC rows in price cache')
   latest=pd.to_datetime(frame.index).tz_localize(None).max().normalize()
   latest_dates[ticker]=latest.date().isoformat()
   if latest<market:issues.append({'ticker':ticker,'reason':'stale','latest_date':latest.date().isoformat()})
  except Exception as exc:
   issues.append({'ticker':ticker,'reason':'missing_or_unreadable','detail':f'{type(exc).__name__}: {exc}'})
 ratio=len(issues)/len(tickers) if tickers else 1.0
 status='complete' if not issues else ('fatal' if ratio>max_incomplete_ratio else 'partial')
 payload={'checked_at':datetime.now().astimezone().isoformat(),'expected_market_date':market.date().isoformat(),
          'status':status,'max_incomplete_ratio':max_incomplete_ratio,
          'universe_count':len(tickers),'complete_count':len(tickers)-len(issues),'issues':issues}
 _atomic_json(report_path,payload)
 if status=='fatal':
  sample=', '.join(f"{x['ticker']}({x['reason']})" for x in issues[:20])
  raise SystemExit(f'Price completeness validation failed: {len(issues)}/{len(tickers)} incomplete>{max_incomplete_ratio:.0%}; {sample}; report={report_path}')
 if issues:
  sample=', '.join(f"{x['ticker']}({x['reason']})" for x in issues[:20])
  print(f'[WARNING] Partial price data: excluding {len(issues)}/{len(tickers)} tickers through {market.date()}: {sample}',flush=True)
 else:print(f'[CHECK] Price completeness: {len(tickers)}/{len(tickers)} through {market.date()}',flush=True)
 return payload

def latest_complete_cache_date(tickers=None,cache_dir=None):
 """대부분 종목이 공유하는 마지막 완성 OHLC 날짜를 반환한다."""
 tickers=list(tickers) if tickers is not None else load_sp500_universe(prefer_cache=True)['ticker'].astype(str).tolist()
 cache_dir=Path(cache_dir) if cache_dir is not None else PRICE_CACHE
 dates=[]
 for ticker in tickers:
  path=cache_dir/f'{ticker}_1d_10y.parquet'
  try:
   frame=pd.read_parquet(path,columns=['Open','High','Low','Close']).dropna(subset=['Open','High','Low','Close'])
   if not frame.empty:dates.append(pd.to_datetime(frame.index).tz_localize(None).max().normalize())
  except (OSError,ValueError,KeyError):
   continue
 if not dates:return None
 return pd.Series(dates).mode().max()

def validate_recommendations():
 html=RECOMMENDATION_REPORT.read_text(encoding='utf-8')
 if '다음 거래일 시가 대기 종목은 진입가와 목표가가 미확정' not in html:
  raise SystemExit('Recommendation validation failed: pending-entry guidance is missing.')
 rows=pd.read_csv(RECOMMENDATIONS)
 if 'state' not in rows or not {'entry_date','entry_ref','target'}.issubset(rows.columns):
  raise SystemExit('Recommendation validation failed: required columns are missing.')
 pending=rows[rows.state.eq('다음 거래일 시가 대기')]
 if not pending.empty and pending[['entry_date','entry_ref','target']].notna().any().any():
  raise SystemExit('Recommendation validation failed: pending rows contain a fabricated entry or target.')
 print(f'[CHECK] Recommendations validated | {len(pending)} pending entries',flush=True)

def _read_csv_or_empty(path):
 try:return pd.read_csv(path)
 except pd.errors.EmptyDataError:return pd.DataFrame()

def validate_channel_snapshot(events_path=DAILY_EVENTS,out_prefix='channel_daily',results_dir=None):
 """일일 이벤트 한 스냅숏이 백테스트 결과에 1:1로 이어졌는지 검증한다."""
 results_dir=Path(results_dir) if results_dir is not None else ROOT/'results'
 events=pd.read_parquet(events_path)
 events=events[(events.source=='channel')&(events.fit_mode=='rolling')].copy()
 events['event_date']=pd.to_datetime(events['date']).dt.tz_localize(None).dt.normalize()
 key=['ticker','event_date','side','channel','mult','bar_idx']
 if events.duplicated(key).any():
  raise SystemExit('Daily snapshot validation failed: duplicate event keys.')
 for side in ('below','above'):
  expected=events[events.side==side][key].copy()
  trades=_read_csv_or_empty(results_dir/f'{out_prefix}_backtest_{side}.csv')
  skipped=_read_csv_or_empty(results_dir/f'{out_prefix}_backtest_{side}_skipped.csv')
  observed=[]
  for frame in (trades,skipped):
   if frame.empty:continue
   missing=[c for c in key if c not in frame]
   if missing:raise SystemExit(f'Daily snapshot validation failed ({side}): missing columns {missing}.')
   frame=frame.copy();frame['event_date']=pd.to_datetime(frame.event_date).dt.tz_localize(None).dt.normalize()
   observed.append(frame[key])
  actual=pd.concat(observed,ignore_index=True) if observed else pd.DataFrame(columns=key)
  if actual.duplicated(key).any():
   raise SystemExit(f'Daily snapshot validation failed ({side}): duplicate backtest keys.')
  check=expected.merge(actual,on=key,how='outer',indicator=True)
  missing_count=int((check._merge=='left_only').sum());unknown_count=int((check._merge=='right_only').sum())
  if missing_count or unknown_count:
   raise SystemExit(f'Daily snapshot validation failed ({side}): missing={missing_count}, unknown={unknown_count}.')
  if not trades.empty:
   integrity_missing=[c for c in ('bar_idx_mismatch','close_mismatch_pct') if c not in trades]
   if integrity_missing:raise SystemExit(f'Daily snapshot validation failed ({side}): missing integrity columns {integrity_missing}.')
   bar_bad=trades.bar_idx_mismatch.astype(str).str.lower().eq('true')
   close_bad=pd.to_numeric(trades.close_mismatch_pct,errors='coerce').abs().gt(.05)
   if bool(bar_bad.any()) or bool(close_bad.any()):
    raise SystemExit(f'Daily snapshot validation failed ({side}): bar mismatch={int(bar_bad.sum())}, close mismatch>{.05}%={int(close_bad.sum())}.')
  if not skipped.empty and 'reason' in skipped:
   fatal=skipped.reason.isin(['price_fetch_failed','date_not_in_price_history'])
   if bool(fatal.any()):
    counts=skipped.loc[fatal,'reason'].value_counts().to_dict()
    raise SystemExit(f'Daily snapshot validation failed ({side}): fatal skips {counts}.')
  print(f'[CHECK] {side}: {len(expected)} events = {len(trades)} trades + {len(skipped)} skips',flush=True)

def pipeline_fingerprint():
 h=hashlib.sha256()
 for path in PIPELINE_FILES:
  h.update(path.relative_to(ROOT).as_posix().encode());h.update(path.read_bytes())
 return h.hexdigest()

def universe_fingerprint():
 tickers=load_sp500_universe(prefer_cache=True)['ticker'].astype(str).tolist()
 return hashlib.sha256('\n'.join(tickers).encode()).hexdigest()

def _atomic_json(path,payload):
 path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.tmp')
 tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)

def _max_feature_date(path=DAILY_FEATURES):
 if not path.exists():return None
 frame=pd.read_parquet(path,columns=['date'])
 if frame.empty:return None
 return pd.to_datetime(frame.date).dt.tz_localize(None).max().normalize()

def read_or_bootstrap_state():
 if STATE_PATH.exists():
  try:state=json.loads(STATE_PATH.read_text(encoding='utf-8'))
  except (OSError,json.JSONDecodeError):return None
  required={'schema_version','last_market_session','pipeline_fingerprint','universe_fingerprint'}
  if state.get('schema_version')!=1 or not required.issubset(state) or not DAILY_EVENTS.exists() or not DAILY_FEATURES.exists():return None
  return state
 data_date=_max_feature_date()
 if data_date is None or not DAILY_EVENTS.exists():return None
 return {'schema_version':1,'last_market_session':data_date.date().isoformat(),
         'pipeline_fingerprint':pipeline_fingerprint(),'universe_fingerprint':universe_fingerprint(),
         'bootstrapped_from_existing':True}

def write_state(market_session,mode):
 events_rows=len(pd.read_parquet(DAILY_EVENTS,columns=['ticker']))
 features_rows=len(pd.read_parquet(DAILY_FEATURES,columns=['ticker']))
 _atomic_json(STATE_PATH,{'schema_version':1,
  'last_market_session':pd.Timestamp(market_session).date().isoformat(),
  'pipeline_fingerprint':pipeline_fingerprint(),'universe_fingerprint':universe_fingerprint(),
  'dashboard_fingerprint':dashboard_fingerprint(),
  'events_rows':events_rows,'features_rows':features_rows,'last_mode':mode,
  'updated_at':datetime.now().astimezone().isoformat()})

def publish_dashboard(expected_date=None,publish=True):
 run('build_daily_best5_dashboard.py');validate_dashboard(expected_date)
 run('build_best5_daily_trades.py');validate_trade_report(expected_date)
 run('build_best5_recommendation_manager.py');validate_recommendations()
 if publish:publish_reports()


def publish_reports():
 validate_dashboard();validate_trade_report();validate_recommendations()
 status=subprocess.run(['git','-c',f'safe.directory={PUBLIC.as_posix()}','-C',str(PUBLIC),'status','--porcelain'],capture_output=True,text=True,check=True).stdout.strip()
 if status:raise SystemExit('Publishing stopped: the public repository has unrelated uncommitted changes.')
 run('publish_report.py','--html','reports/best5-daily-trades.html','--slug','best5-daily-trades','--title','Best5 최근 6개월 매매 내역','--description','일일 스크리닝과 같은 검증 원장의 진입·청산·보유 내역, 종목·전략 검색과 CSV 다운로드')
 run('publish_report.py','--html','reports/best5_recommendation_manager.html','--slug','best5-recommendation-manager','--title','Best5 최근 7일 추천·보유 관리','--description','최신 완료 거래일 신호와 다음 거래일 시가 대기 후보를 진입가 미확정 상태로 표시하는 추천 관리 화면')
 run('publish_report.py','--html','reports/best5-daily-dashboard.html','--slug','best5-daily-dashboard','--title','Best5 일일 매매 대시보드','--description','공통 백테스트 엔진의 누적 보유·6개월 매매 내역과 초기화·원본·ATR 성과 비교')
 print('\nComplete: https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html')

def run_full_pipeline(out_suffix='daily',publish=True,market_date=None):
 market=pd.Timestamp(market_date if market_date is not None else latest_market_date()).normalize()
 run('fetch_daily_prices.py','--period','10y','--max-age-hours','0')
 validate_price_completeness(market)
 run('build_events.py','--timeframe','1d','--fit-modes','rolling','--skip-trendline','--workers','3','--out-suffix',out_suffix)
 run('build_features.py','--timeframe','1d','--out-suffix',out_suffix,'--workers','3','--skip-mcap','--earnings-max-age-days','36500')
 if out_suffix=='daily':
  run('backtest_channel_events.py','--events-path','results/events_1d_daily.parquet','--out-prefix','channel_daily')
  validate_channel_snapshot()
  publish_dashboard(market,publish=publish)

def compare_parquet_by_ticker(left,right,sort_cols):
 left=Path(left);right=Path(right)
 # 두 빌더가 같은 sort_cols로 저장하므로 전체 파일을 메모리에 두 벌 올리지 않고
 # 컬럼별로 순서와 값을 비교한다. 70MB 피처 파일도 낮은 메모리로 검증 가능하다.
 import pyarrow.parquet as pq
 left_pf=pq.ParquetFile(left);right_pf=pq.ParquetFile(right)
 columns=left_pf.schema.names
 if columns!=right_pf.schema.names or left_pf.metadata.num_rows!=right_pf.metadata.num_rows:return False
 for column in columns:
  a=pd.read_parquet(left,columns=[column]).reset_index(drop=True)
  b=pd.read_parquet(right,columns=[column]).reset_index(drop=True)
  try:pd.testing.assert_frame_equal(a,b,check_dtype=False,check_exact=False,rtol=1e-9,atol=1e-12)
  except AssertionError:return False
 return True

def run_incremental(publish=True):
 market=pd.Timestamp(latest_market_date()).normalize();state=read_or_bootstrap_state()
 if state is None:
  print('[incremental] 기준 산출물이 없어 전체 재계산으로 전환합니다.',flush=True)
  run_full_pipeline(market_date=market,publish=publish);write_state(market,'full-bootstrap');return
 baseline=pd.Timestamp(state['last_market_session']).normalize()
 cache_date=latest_complete_cache_date()
 if cache_date is not None and baseline>cache_date:
  print(f'[WARNING] 저장 기준일이 완성 가격 기준일보다 앞서 있어 교정합니다: state={baseline.date()} -> prices={cache_date.date()}',flush=True)
  write_state(cache_date,'state-price-date-correction');baseline=cache_date
 data_date=_max_feature_date()
 if data_date is not None and baseline>data_date:
  print(f'[WARNING] 저장 기준일이 실제 피처 기준일보다 앞서 있어 교정합니다: state={baseline.date()} -> data={data_date.date()}',flush=True)
  write_state(data_date,'state-data-date-correction');baseline=data_date
 if baseline>market:
  if cache_date is not None and data_date is not None and min(cache_date,data_date)>=baseline:
   print(f'[WARNING] ETF 조회 지연: market={market.date()}; 검증된 가격·피처·운용 기준일 {baseline.date()}을 유지합니다.',flush=True)
   market=baseline
  else:
   raise SystemExit('시장 조회와 저장 기준일이 일치하지 않아 발행을 중단합니다. 원장을 과거 날짜로 되돌리지 않습니다.')
 if market<=baseline:
  if state.get('dashboard_fingerprint')!=dashboard_fingerprint() or not TRADE_REPORT.exists():
   print('[dashboard] 운용 화면 코드 변경 — 동일 거래일까지 재검증·발행합니다.',flush=True)
   publish_dashboard(baseline,publish=publish);write_state(baseline,'dashboard-refresh');return
  print(f'[NOOP] 신규 거래 봉 없음: market={market.date()} state={baseline.date()}',flush=True)
  if not STATE_PATH.exists():write_state(baseline,'bootstrap-noop')
  return
 if state.get('pipeline_fingerprint')!=pipeline_fingerprint() or state.get('universe_fingerprint')!=universe_fingerprint():
  print('[incremental] 코드/설정/유니버스 변경 감지 — 전체 재계산합니다.',flush=True)
  run_full_pipeline(publish=publish,market_date=market);write_state(market,'full-fallback');return
 base=baseline.date().isoformat()
 run('fetch_daily_prices.py','--period','10y','--max-age-hours','0')
 validate_price_completeness(market)
 run('build_events.py','--timeframe','1d','--fit-modes','rolling','--skip-trendline','--workers','3','--out-suffix','daily','--incremental-from',base,'--overlap-bars','61')
 run('build_features.py','--timeframe','1d','--out-suffix','daily','--workers','3','--skip-mcap','--incremental-from',base,'--overlap-bars','5','--earnings-max-age-days','36500')
 run('backtest_channel_events.py','--events-path','results/events_1d_daily.parquet','--out-prefix','channel_daily','--incremental-from',base,'--overlap-bars','61')
 validate_channel_snapshot();publish_dashboard(market,publish=publish);write_state(market,'incremental')

def run_parity():
 parity_events=ROOT/'results'/'events_1d_parity.parquet';parity_features=ROOT/'results'/'features_1d_parity.parquet'
 try:
  run_full_pipeline('parity',publish=False)
  same_events=compare_parquet_by_ticker(DAILY_EVENTS,parity_events,['date','source','channel','mult','fit_mode','side'])
  same_features=compare_parquet_by_ticker(DAILY_FEATURES,parity_features,['date'])
  if same_events and same_features:
   print('[PARITY] 증분 결과와 전체 재계산 결과가 일치합니다.',flush=True)
   write_state(_max_feature_date(),'parity-verified');return
  print('[PARITY] 차이 감지 — 검증된 전체 결과를 기준 파일로 교체합니다.',flush=True)
  os.replace(parity_events,DAILY_EVENTS);os.replace(parity_features,DAILY_FEATURES)
  run('backtest_channel_events.py','--events-path','results/events_1d_daily.parquet','--out-prefix','channel_daily')
  validate_channel_snapshot();publish_dashboard();write_state(_max_feature_date(),'parity-replaced')
 finally:
  parity_events.unlink(missing_ok=True);parity_features.unlink(missing_ok=True)

def refresh_earnings():
 tickers=load_sp500_universe(prefer_cache=True)['ticker'].tolist()
 print(f'[earnings] weekly refresh: {len(tickers)} tickers',flush=True)
 load_earnings_dates(tickers,max_age_days=-1)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--mode',choices=('incremental','full','parity','earnings-refresh'),default='incremental')
 p.add_argument('--no-publish',action='store_true',help='검증·화면 생성만 수행하고 외부 발행 생략')
 args=p.parse_args()
 if args.mode=='incremental':run_incremental(publish=not args.no_publish)
 elif args.mode=='full':
  market=pd.Timestamp(latest_market_date()).normalize();run_full_pipeline(publish=not args.no_publish,market_date=market);write_state(market,'full')
 elif args.mode=='parity':run_parity()
 else:refresh_earnings()
if __name__=='__main__':main()
