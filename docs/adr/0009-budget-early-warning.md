# 9. Budget early warning from past months' rest-of-month spending

Date: 2026-12-06. Status: accepted.

## Context

Milestone 5 adds monthly budgets per category. A budget should warn while there is still time
to change course, not after the limit is passed, and should not call a rent paid on the 3rd
"ahead of pace". We needed a rule for the state of each budget: on track, watch, likely over,
over.

We scored the candidates on PakLedger (`docs/results/budgets.md`): four personas, two seeds,
every month of 2025, each category with the limit the app would suggest (median of the three
months before plus 5%, rounded up), assessed on every day with the data up to that day.
1,379 budget-months, 237 of which ended over.

| Method | Caught before the limit was passed | Median lead | Warnings that ended within the limit |
| --- | ---: | ---: | ---: |
| Past months' rest-of-month, 5 of 6 months (the app) | 35% | 10 days | 79% (31% ended under 90% of the limit) |
| Milestone 4 forecast interval, chance >= 80% | 32% | 4 days | 76% (35%) |
| Past months' pace (spent / usual share), 4 of 6 | 35% | 12 days | 82% (33%) |
| Straight-line pace | 60% | 12 days | 87% (36%), and 85% of good months warned |
| No forecast (told when over) | 0% | 0 | none |

## Decision

- **Pace marker**: where spending would be today to land on the limit, following how the
  category usually spreads over the month (median cumulative share by day over the last three
  months). Rent paid on the 3rd puts most of the month's share on day 3.
- **Chance of going over**: for each of the last six complete months, add what was spent after
  this day of the month to what is spent so far; the chance is the share of those months that
  would end over the limit. A school fee paid one month in six adds a one-in-six chance instead
  of a sixth of the fee to every month, which is what the averaged forecast did.
- **States**: over when spent > limit; likely over when the chance is at least 80% (five of six
  months); watch at 50% or when spending is 25% ahead of the pace marker; otherwise on track.
- **Projection**: the light bar and "heading for" figure stay the milestone 4 forecaster (monthly
  profile per category), so the Budgets page and the Overview tell the same story.

## Consequences

- Most warnings fire for months that end close to the limit. With suggested limits only 5%
  above a usual month, half of the good months end within 10% of the limit, so a strict false
  alarm rate is high for every method. The table also shows clear false alarms (months ending
  below 90%). A user who sets a tighter limit gets earlier and more reliable warnings.
- PakLedger spends a fixed monthly budget per category, so a heavy start is followed by a
  lighter end; methods that add a usual rest-of-month overestimate those months. Real spending
  is less tightly budgeted; the gold set will show whether the threshold should move.
- Fixed payments (rent, family transfers, charity) cannot be warned about before they land; the
  table counts them as missed rather than hiding them.
- The rule needs six months of history for its full strength; with fewer it uses the months it
  has, and with none it falls back to the forecast interval.
