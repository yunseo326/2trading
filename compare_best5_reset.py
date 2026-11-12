"""Compare fixed-origin portfolios and independent six-month cold starts with one engine."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import pandas as pd
import best5_runtime as rt

OUT=rt.RESULTS/'best5_comparison'


def fixed_run(data,version,start,end,digest,include_tkfib=False):
    name=version+('_five' if include_tkfib else '_four')
    marker=OUT/f'{name}.json';curvefile=OUT/f'{name}_nav.parquet'
    tag=f'{digest}:{rt.engine_fingerprint()}:{start}:{end}'
    if marker.exists() and curvefile.exists():
        saved=json.loads(marker.read_text(encoding='utf-8'))
        if saved.get('tag')==tag:
            return saved['rows'],pd.read_parquet(curvefile),saved['summaries']
    rows,nav,summaries=rt.run_variant(data,version,start,end,include_tkfib)
    nav.to_parquet(curvefile)
    marker.write_text(json.dumps(dict(tag=tag,rows=rt.safe_records(rows),summaries=summaries),
                                 ensure_ascii=False,allow_nan=True),encoding='utf-8')
    print(f'[fixed] {name}: {len(rows)} accepted',flush=True)
    return rows,nav,summaries


def build_comparison(data,end,digest,history_windows=True):
    OUT.mkdir(exist_ok=True,parents=True)
    start=pd.Timestamp(rt.config()['replay_start'])
    variants={}
    for name,version,five in [('ATR 개선판·4전략','atr_v2',False),
                              ('원본 규칙·공통 4전략','best5_v1',False),
                              ('원본 Best5·5전략','best5_v1',True)]:
        rows,nav,summaries=fixed_run(data,version,start,end,digest,five)
        variants[name]=(rows,nav,summaries,version,five)
    saved_path=OUT/'comparison.json'
    if saved_path.exists():
        saved=json.loads(saved_path.read_text(encoding='utf-8'))
        required=24 if history_windows else 3
        if saved.get('source_fingerprint')==digest and len(saved.get('windows',[]))>=required:
            return saved,variants
    ends=[end]
    if history_windows:
        ends=[pd.Timestamp(x) for x in ['2023-06-30','2023-12-29','2024-06-28','2024-12-31',
                                      '2025-06-30','2025-12-31','2026-06-30']]+[end]
    windows=[]
    for stop in ends:
        if stop>end:continue
        begin=stop-pd.DateOffset(months=6)
        for name,(rows,nav,_,version,five) in variants.items():
            cold_rows,cold_nav,_=rt.run_variant(data,version,begin,stop,five)
            warm=rt.period_metrics(nav,rows,begin,stop)
            cold=rt.period_metrics(cold_nav,cold_rows,begin,stop)
            warm_ids={rt.trade_id(x) for x in rows if begin<=pd.Timestamp(x['entry_date'])<=stop}
            cold_ids={rt.trade_id(x) for x in cold_rows}
            windows.append(dict(variant=name,start=str(begin.date()),end=str(stop.date()),
                continued=warm,cold_start=cold,only_continued=len(warm_ids-cold_ids),
                only_cold=len(cold_ids-warm_ids)))
        print(f'[window] {begin.date()}~{stop.date()}',flush=True)
    comparison=dict(as_of=str(end.date()),fixed_start=str(start.date()),engine='daily_mtm_asof_v1',
        source_fingerprint=digest,windows=windows,
        full=[dict(variant=name,**rt.period_metrics(nav,rows,start,end))
              for name,(rows,nav,*_) in variants.items()],
        interpretation='6개월 초기화는 각 구간 시작에 빈 포트폴리오로 출발한 독립 실험입니다. '
            '매일 다시 계산한 6개월 수익률을 이어 붙인 운용 성과가 아닙니다. '
            '전략 계좌는 처음 동일 자본으로 시작하고 이후 계좌 간 재배분하지 않습니다. '
            '수수료·슬리피지·세금 미반영. 현재 유니버스와 현재 시세 수정본에 기반합니다. '
            '2010년부터의 과거 보고서 재현이 아니라 동일 입력·엔진으로 다시 비교한 결과입니다.')
    (OUT/'comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2),encoding='utf-8')
    flat=[]
    for w in windows:
        for mode in ('continued','cold_start'):
            flat.append(dict(variant=w['variant'],start=w['start'],end=w['end'],mode=mode,**w[mode]))
    pd.DataFrame(flat).to_csv(OUT/'comparison.csv',index=False,encoding='utf-8-sig')
    return comparison,variants


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--latest-only',action='store_true')
    args=parser.parse_args()
    u,q,end,channel,events=rt.local_context()
    data,pending,digest=rt.build_candidates(u,end,channel,events)
    build_comparison(data,end,digest,not args.latest_only)


if __name__=='__main__':main()
