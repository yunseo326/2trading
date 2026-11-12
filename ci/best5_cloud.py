"""Private, durable runtime snapshots for GitHub-hosted Best5 daily runs.

Only the allowlisted market data and simulated runtime are archived. Browser
personal books, credentials and yfinance cookie databases are never included.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import requests

TAG='best5-runtime-v1'
PATTERNS=(
    'cache/prices/*_1d_10y.parquet','cache/universe/sp500_*.csv',
    'cache/earnings/earnings_*.json',
    'results/events_1d_daily.parquet','results/features_1d_daily.parquet',
    'results/channel_daily_backtest_*.csv',
    'results/daily_price_quality.json','results/daily_update_state.json',
    'results/best5_runtime_state.json','results/best5_daily_equity.csv',
    'results/best5_runtime_candidates.*','results/best5_runtime_pending.parquet',
    'results/best5_dashboard_validation.json','results/best5_daily_trades_validation.json',
    'results/best5_daily_holdings.csv','results/best5_daily_actions.csv',
    'results/best5_daily_trade_journal.csv','results/best5_recommendations_last7d.csv',
    'results/best5_comparison/*.json','results/best5_comparison/*.parquet',
    'results/best5_comparison/*.csv',
    'reports/best5-daily-dashboard.html','reports/best5-daily-trades.html',
    'reports/best5_recommendation_manager.html',
)
REQUIRED={
    'results/daily_update_state.json','results/daily_price_quality.json',
    'results/events_1d_daily.parquet','results/features_1d_daily.parquet',
    'results/channel_daily_backtest_below.csv','results/channel_daily_backtest_above.csv',
    'results/best5_runtime_state.json','results/best5_daily_equity.csv',
    'results/best5_dashboard_validation.json','results/best5_daily_trades_validation.json',
    'reports/best5-daily-dashboard.html','reports/best5-daily-trades.html',
    'reports/best5_recommendation_manager.html',
}

def allowed(name):
    p=PurePosixPath(name)
    return (not p.is_absolute() and '..' not in p.parts and '\\' not in name
            and any(p.match(pattern) for pattern in PATTERNS))

def digest(data):
    return hashlib.sha256(data).hexdigest()

def pack(path,root=ROOT):
    import best5_runtime as rt
    files=sorted({p for pattern in PATTERNS for p in root.glob(pattern) if p.is_file() and not p.is_symlink()})
    names={p.relative_to(root).as_posix() for p in files}
    if missing:=REQUIRED-names:raise ValueError(f'Missing canonical state files: {sorted(missing)}')
    if not any(x.startswith('cache/prices/') for x in names) or not any(x.startswith('cache/universe/') for x in names):
        raise ValueError('Market data snapshots are mandatory; cold-start is forbidden.')
    state=json.loads((root/'results/best5_runtime_state.json').read_text(encoding='utf-8'))
    manifest={'schema':1,'as_of':state['as_of'],'engine_fingerprint':state['engine_fingerprint'],
              'files':{p.relative_to(root).as_posix():digest(p.read_bytes()) for p in files}}
    if manifest['engine_fingerprint']!=rt.engine_fingerprint():
        raise ValueError('Engine fingerprint differs from the accepted runtime.')
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with tarfile.open(path,'w:gz') as archive:
        data=json.dumps(manifest,ensure_ascii=False,sort_keys=True).encode('utf-8')
        info=tarfile.TarInfo('best5-state-manifest.json');info.size=len(data)
        archive.addfile(info,io.BytesIO(data))
        for p in files:archive.add(p,arcname=p.relative_to(root).as_posix(),recursive=False)
    print(f"[STATE] Packed {len(files)} files, as_of={manifest['as_of']}, sha256={digest(path.read_bytes())}",flush=True)
    return manifest

def unpack(path,root=ROOT,verify_engine=True):
    with tarfile.open(path,'r:gz') as archive:
        members=archive.getmembers();by_name={m.name:m for m in members}
        if len(by_name)!=len(members):raise ValueError('Duplicate archive member.')
        manifest_member=by_name.get('best5-state-manifest.json')
        if manifest_member is None or not manifest_member.isfile():raise ValueError('Missing state manifest.')
        manifest=json.load(archive.extractfile(manifest_member))
        expected=manifest['files']
        if manifest.get('schema')!=1 or REQUIRED-set(expected):raise ValueError('Incomplete canonical manifest.')
        if set(by_name)!=(set(expected)|{'best5-state-manifest.json'}):raise ValueError('Unexpected archive members.')
        if verify_engine:
            import best5_runtime as rt
            if manifest['engine_fingerprint']!=rt.engine_fingerprint():
                raise ValueError('Runtime/source fingerprint mismatch. Review source changes; never reset state.')
        # Validate every path and checksum before writing any state.
        for name,sha in expected.items():
            m=by_name[name]
            if not allowed(name) or not m.isfile():raise ValueError(f'Unsafe runtime member: {name}')
            if digest(archive.extractfile(m).read())!=sha:raise ValueError(f'Runtime checksum mismatch: {name}')
        for name in expected:
            target=root/name
            if not target.resolve().is_relative_to(root.resolve()):raise ValueError('Unsafe target path.')
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.extractfile(by_name[name]).read())
    print(f"[STATE] Restored {len(expected)} files, as_of={manifest['as_of']}",flush=True)
    return manifest

def session():
    s=requests.Session()
    s.headers.update({'Authorization':'Bearer '+os.environ['GH_TOKEN'],
                      'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
    return s

def api(s,method,url,**kwargs):
    r=s.request(method,url,timeout=180,**kwargs)
    if not r.ok:raise RuntimeError(f'GitHub API HTTP {r.status_code}: {method} {url.split("?")[0]}')
    return r.json() if r.content else {}

def release(s):
    repo=os.environ['BEST5_STATE_REPO']
    return api(s,'GET',f'https://api.github.com/repos/{repo}/releases/tags/{TAG}')

def restore():
    s=session();rel=release(s)
    assets=[];page=1
    while True:
        batch=api(s,'GET',rel['assets_url'],params={'per_page':100,'page':page})
        assets.extend(batch)
        if len(batch)<100:break
        page+=1
    assets=[x for x in assets if re.fullmatch(r'best5-state-[A-Za-z0-9-]+\.tar\.gz',x['name']) and x['state']=='uploaded']
    if not assets:raise RuntimeError('No validated runtime snapshot. Upload the canonical seed; do not bootstrap.')
    asset=max(assets,key=lambda x:x['id'])
    r=s.get(asset['url'],headers={'Accept':'application/octet-stream'},timeout=180)
    r.raise_for_status()
    if asset.get('digest') and asset['digest']!='sha256:'+digest(r.content):raise ValueError('Asset digest mismatch.')
    path=ROOT/'results/cloud/restored.tar.gz';path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(r.content)
    unpack(path)
    path.unlink()

def save():
    import daily_one_click as daily
    daily.validate_dashboard();daily.validate_trade_report();daily.validate_recommendations()
    name=f"best5-state-{os.environ['GITHUB_RUN_ID']}-{os.environ['GITHUB_RUN_ATTEMPT']}.tar.gz"
    path=ROOT/'results/cloud'/name;pack(path)
    s=session();rel=release(s)
    if any(x['name']==name for x in rel['assets']):raise RuntimeError('Immutable state asset already exists.')
    url=rel['upload_url'].split('{')[0]
    with path.open('rb') as stream:
        api(s,'POST',url,params={'name':name},headers={'Content-Type':'application/gzip'},data=stream)
    path.unlink()
    print('[STATE] Successful runtime saved privately.',flush=True)

def verify_public():
    import daily_one_click as daily
    wanted=json.loads((ROOT/'results/daily_update_state.json').read_text())['last_market_session']
    expected={}
    for slug,local in [('best5-daily-dashboard','best5-daily-dashboard'),('best5-daily-trades','best5-daily-trades')]:
        html=(ROOT/f'reports/{local}.html').read_text(encoding='utf-8')
        expected[slug]=json.loads(re.search(r'<script id="payload" type="application/json">(.*?)</script>',html,re.S).group(1))
    for attempt in range(60):
        good=True
        for slug,payload in expected.items():
            r=requests.get(f'https://yunseo326.github.io/breakout-report/reports/{slug}.html',
                params={'run':os.environ.get('GITHUB_RUN_ID','manual'),'attempt':attempt},timeout=30)
            m=re.search(r'<script id="payload" type="application/json">(.*?)</script>',r.text,re.S)
            actual=json.loads(m.group(1)) if r.ok and m else {}
            good &= actual.get('as_of')==wanted and actual.get('journal')==payload['journal']
        if good:
            print(f'[PAGES] Verified public dashboard and journal through {wanted}.',flush=True)
            return
        time.sleep(5)
    raise RuntimeError('Pages did not serve the validated snapshot within five minutes.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('command',choices=['pack','restore','publish','save','verify-public'])
    p.add_argument('--output',default='results/cloud/best5-state-seed.tar.gz');args=p.parse_args()
    if args.command=='pack':pack(ROOT/args.output)
    elif args.command=='restore':restore()
    elif args.command=='save':save()
    elif args.command=='verify-public':verify_public()
    else:
        import daily_one_click as daily
        daily.publish_reports()

if __name__=='__main__':main()
