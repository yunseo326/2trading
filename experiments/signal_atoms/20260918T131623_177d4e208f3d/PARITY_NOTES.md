# Panel signal parity notes

The comparison uses the common available interval for each legacy
strategy/version and new atom, restricted to tickers present in the new signal
run.  It compares unique `(ticker, signal_date)` keys only; fills, exits,
portfolio selection, and returns are outside this check.

## Result

- Overall weighted legacy-key recall: **66.53%**.
- Sector reversal: **97.36%** weighted recall.
- Sector residual momentum: **97.61%**.
- Sector-neutral momentum: **94.44%**.
- Sector OLS families combined: **70.39%**.  The z-score variants are
  87.70%–88.24%; RMSE2 variants are 37.05%–42.66%.
- PCA families combined: **39.01%**.  Individual variants range from
  14.79% to 63.76%.

## Interpretation

The new implementation calls the same causal research primitives, but its
stock input is the frozen split-adjusted Primary snapshot beginning in 2014.
The legacy ledger used the older auto-adjusted cache with a longer history.
This is directly visible in `manifest.json` and is an intentional input-contract
change, not silently normalized away.

The following explanation is an inference from the implementations and the
observed pattern.  Simple cross-sectional ranking is comparatively stable,
while rolling RMSE and PCA are highly sensitive to the changed return panel.
In addition, both PCA and the rolling channel refit every 21 sessions on a grid
anchored to the input start; changing the history start changes all later refit
dates.  Therefore the low PCA/RMSE key match must be treated as a material
non-parity result even though the formulas are the same.

Use `panel_signal_parity.csv` for version-level counts and
`panel_signal_parity_exceptions.csv` for every `LEGACY_ONLY`/`NEW_ONLY` key.
