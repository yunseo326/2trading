"""가격부터 GitHub Pages까지 Best5 일일 대시보드를 한 번에 갱신."""
from pathlib import Path
import subprocess,sys
ROOT=Path(__file__).parent;PY=Path(sys.executable);PUBLIC=Path(r'C:\Users\SAMSUNG\breakout-report')
def run(*args):
 print('\n▶',' '.join(map(str,args)),flush=True);subprocess.run([str(PY),*map(str,args)],cwd=ROOT,check=True)
def main():
 run('fetch_daily_prices.py','--period','10y','--max-age-hours','0')
 run('build_events.py','--timeframe','1d','--fit-modes','rolling','--skip-trendline','--workers','3')
 run('build_features.py','--timeframe','1d','--out-suffix','daily','--workers','3','--skip-mcap')
 run('backtest_channel_events.py','--out-prefix','channel_daily')
 run('build_daily_best5_dashboard.py')
 status=subprocess.run(['git','-c',f'safe.directory={PUBLIC.as_posix()}','-C',str(PUBLIC),'status','--porcelain'],capture_output=True,text=True,check=True).stdout.strip()
 if status:raise SystemExit('공개 저장소에 다른 미커밋 변경이 있어 자동 발행을 중단했습니다.')
 run('publish_report.py','--html','reports/best5-daily-dashboard.html','--slug','best5-daily-dashboard','--title','Best5 일일 매매 대시보드','--description','오늘 매수·청산·주의·목표근접 종목과 현재가·손절가·목표가')
 print('\n완료: https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html')
if __name__=='__main__':main()
