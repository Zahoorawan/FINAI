# 3. SMS are read field by field, with sender profiles

Status: accepted for milestone 1; revisit when the gold set exists (2026-12-06)

The report plans per-sender regex templates with an LLM fallback. Until the ~600-message gold set is collected from public bank material, we have no verified real formats, and writing templates against invented formats would only test themselves. So milestone 1 reads each field (amount, balance, direction, date, account, counterparty, reference, channel) with cue-word rules that work across formats, plus sender profiles for institution and default channel. Exact per-sender templates are added as the gold set arrives, and the LLM fallback plugs in through the `Extractor` protocol. The evaluation compares the three, as the data plan asks.
