Incomplete same-input replay, stopped before serialization due to severe
multi-threaded pandas contention. Replaced by a four-process replay; each
process receives a ticker slice and does not re-read the full CSV.
