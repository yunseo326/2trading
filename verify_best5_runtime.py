"""Verify that appending the newest session cannot rewrite an earlier trading prefix."""
import json
import numpy as np
import pandas as pd
import best5_runtime as rt


def main():
    state=json.loads((rt.RESULTS/'best5_runtime_state.json').read_text(encoding='utf-8'))
    data=pd.read_parquet(rt.RESULTS/'best5_runtime_candidates.parquet')
    full=pd.read_parquet(rt.RESULTS/'best5_comparison/atr_v2_four_nav.parquet')
    end=pd.Timestamp(state['as_of'])
    cutoff=full.index[full.index<end][-1]
    prior,nav,_=rt.run_variant(data,'atr_v2',rt.config()['replay_start'],cutoff)
    changes=rt.check_continuity(prior,state['journal'],cutoff)
    if changes:raise AssertionError(changes[:10])
    expected=full.loc[nav.index,'nav']
    np.testing.assert_allclose(nav.nav,expected,rtol=1e-10,atol=1e-6)
    selected=[x for x in state['journal'] if pd.Timestamp(x['entry_date'])<=cutoff]
    assert len(prior)==len(selected)
    result=dict(as_of=state['as_of'],prefix_asof=str(cutoff.date()),accepted_prefix=len(prior),
                changed_orders=0,max_nav_difference=float(np.abs(nav.nav-expected).max()),
                engine_fingerprint=rt.engine_fingerprint(),status='PASS')
    (rt.RESULTS/'best5_runtime_parity.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
