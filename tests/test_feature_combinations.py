import numpy as np
import pandas as pd

from analyze_feature_combinations import atom_mask, best_bucket, best_category


def test_best_category_ignores_tiny_high_return_bucket():
    df = pd.DataFrame({
        "state": ["common"] * 300 + ["tiny"] * 5,
        "fwd_ret_60": [2.0] * 300 + [100.0] * 5,
    })
    value, _ = best_category(df, "state")
    assert value == "common"


def test_best_bucket_uses_training_returns_only():
    df = pd.DataFrame({
        "x": [10.0] * 250 + [40.0] * 250,
        "fwd_ret_60": [1.0] * 250 + [4.0] * 250,
    })
    (lo, hi), _ = best_bucket(df, "x", [-np.inf, 30, np.inf], ["low", "high"])
    assert lo == 30 and np.isposinf(hi)


def test_atom_mask_applies_frozen_range_to_new_data():
    df = pd.DataFrame({"rsi": [20.0, 30.0, 30.1, np.nan]})
    atom = {"kind": "range", "col": "rsi", "lo": -np.inf, "hi": 30}
    assert atom_mask(df, atom).tolist() == [True, True, False, False]
