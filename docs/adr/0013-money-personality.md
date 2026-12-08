# 13. Money personality: k-means on habit numbers, learned on synthetic users, matched on the server

Date: 2026-12-09. Status: accepted.

## Context

Behaviour insights (milestone 9) report single habits: "you spend 40% more in the week after
payday". Users and examiners also ask the overall question, "what kind of spender am I?". The answer
should come from data rather than thresholds we picked, be explainable, give the same answer for
the same data, and keep the user's data on our server.

We considered three ways:

- **Rules** (if savings > 20% then "Saver"): easy to explain, but the types and the cut-offs are
  our guesses.
- **A Gemini prompt** over the user's habits: fluent, but it sends more data to Google, can give a
  different answer each time, and cannot be evaluated.
- **Clustering** the habit numbers of many users: the types come from the data, each type has a
  centre that explains it, and matching is cheap and deterministic. There is no labelled data, so
  supervised learning is not an option.

## Decision

1. **Seven habit numbers** per user over the last six months (`features.py`): savings rate, months
   over income, fixed-cost share, treats share, weekend lift, payday lift and big-purchase share.
   The same code computes them for synthetic and real users.
2. **Training population.** There are not enough real users, so PakLedger generates 1,200 users:
   the four personas, each varied in how much of income is spent, how much goes on treats, how
   strongly purchases pull to weekends and to payday week, and how uneven purchase sizes are. Three
   new persona knobs (`weekend_pull`, `payday_pull`, `lumpiness`) do this; their defaults leave
   the standard personas' ledgers byte-for-byte unchanged.
3. **k-means** (numpy, k-means++ starts, 30 restarts) on standardised numbers capped at ±2.5
   standard units. k from 4 to 8: silhouette is almost flat across k, so among the k within 0.01
   of the best silhouette we keep the most stable one (adjusted Rand index against models trained on
   three other populations). That gives k = 5.
4. **Names** come from the habit that sets each centre furthest from average, each name used once
   (`name_clusters`), from a fixed list with a summary and a tip each (`KINDS`).
5. **Matching in the app** (`model.py`) is plain Python: standardise, nearest centre, and explain
   with the type's defining habits that the user shares, each with the user's number and the typical
   one. A number that cannot be worked out (no income recorded) is left out of the distance. The
   model is a small JSON file kept in git, so the app needs no ML libraries.

## Measurement choices that mattered

- Big purchases are counted **per purchase** (spending in purchases over three times the user's
  median one), not as "share of spending on the busiest days". The day-based measure mostly told
  students apart from everyone else, because students buy less often; it tracked the planted
  habit at 0.19 correlation, the per-purchase one at 0.69.
- The weekend and payday comparisons **cap each purchase** at three times the usual one, so one
  laptop or wedding outfit does not decide when someone spends most. This raised their agreement
  with the planted habit from about 0.64 to 0.85 (weekend) and 0.95 (payday).

## Results (docs/results/personality.md)

Silhouette 0.18 on training users and 0.18 on held-out users matched by the app's code; stability
ARI 0.72. A silhouette near 0.2 means the types are regions of a continuum, not separate groups:
people blend into each other. The app says so: when a user is nearly as close to a second type it
shows "also close to" that type rather than forcing a label.

## Consequences

- The types are learned from synthetic users, so they partly reflect how PakLedger was designed.
  With enough consenting real users, retrain on their habit numbers (the same command) and compare.
- More types (k = 6 to 8 adds Payday Splurger, Impulse Spender, Weekend Spender, Fixed-Cost Carrier)
  are possible but less stable; the report lists them per k.
- Working out the personality sends nothing to Gemini, and the Overview card never involves it. When
  the user asks the assistant, the `money_personality` tool's result (type, reasons with their
  numbers, tip) goes to Gemini to be phrased, like every tool result; no transactions are sent for it.
