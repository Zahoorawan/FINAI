# 4. A category_overrides table for user corrections

Status: accepted (2026-12-06)

FR-12 asks that a user's correction is remembered for the same merchant. The report's 17 tables have no place for per-user merchant rules, so `category_overrides (user_id, merchant_key, category_id)` is added. It is the first step in categorisation and feeds the retraining set later.
