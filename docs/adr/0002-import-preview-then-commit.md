# 2. Every import is a preview first

Status: accepted (2026-12-06)

Pasted SMS and uploaded statements are parsed into an `import_batches` row holding the parsed rows as JSON. Nothing enters the ledger until the user confirms (FR-11). Commit re-checks duplicates, so a preview left open while another import lands cannot double-store a payment. The agent's write tools will use the same confirm-then-commit shape (FR-23).
