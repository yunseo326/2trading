This run uses the Core snapshot manifest e2be552e... with 500 symbols.
The preserved external canonical uses staging manifest e985a88c... with 501
symbols, including HUBB. Do not promote this run as identical to that canonical.
On the exact Core inputs, 500 x 28 single-name component recompositions have
zero differences against the preserved functions. Cross-snapshot ledger parity
fails primarily because of HUBB coverage and a few serialized-price boundary
differences. A separate same-staging-input run is required for canonical parity.
