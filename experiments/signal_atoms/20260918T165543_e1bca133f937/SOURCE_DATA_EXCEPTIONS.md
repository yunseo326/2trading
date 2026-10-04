Source staging exceptions are preserved, not repaired or aliased:

- FDXF: YFPricesMissingError, no source price data for 2014-2025.
- HONA: YFPricesMissingError, no source price data for 2014-2025.

Evidence: data/snapshot_staging/primary_sp500_20260916/exceptions.csv.
The source staging price universe has 501 valid tickers including SPY and HUBB.
The separate Core immutable snapshot excludes HUBB and has 500 tickers; it
must not be substituted as the same input in legacy entry-key parity.
