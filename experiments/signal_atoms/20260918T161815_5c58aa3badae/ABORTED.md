This incomplete expanded replay was stopped before output serialization.
The full expanded pipeline unnecessarily re-read the entire snapshot CSV per
ticker and recomputed unchanged channel fits. It is not a canonical result.
External-only replay reads prices once and computes only the requested atoms.
