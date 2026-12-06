# Budget early warning

Data: PakLedger v2, four personas, seeds 1-2, every month of 2025. Each category the app would suggest a budget for gets the suggested limit (median of the three months before, plus 5%, rounded up), and is assessed on every day of the month with the data up to that day. 1379 budget-months, of which 237 ended over the limit. Regenerate with `python -m finai.evaluation budgets`.

| Method | Overspent months caught early | Median lead (days) | Mean lead (days) | Warnings | False alarms (share of warnings) | Clear false alarms (ended under 90%) | Good months warned |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Past months' rest-of-month, chance >= 50% | 158/237 (67%) | 15 | 16.1 | 780 | 622 (80%) | 36% | 54.5% |
| Past months' rest-of-month, chance >= 65% | 125/237 (53%) | 13 | 14.5 | 603 | 478 (79%) | 33% | 41.9% |
| Past months' rest-of-month, chance >= 80% (the app) | 84/237 (35%) | 10 | 12.5 | 408 | 324 (79%) | 31% | 28.4% |
| Past months' rest-of-month, chance >= 100% | 64/237 (27%) | 8 | 11.3 | 234 | 170 (73%) | 29% | 14.9% |
| Forecast interval (normal), chance >= 70% | 97/237 (41%) | 6 | 9.6 | 486 | 389 (80%) | 35% | 34.1% |
| Forecast interval (normal), chance >= 80% | 75/237 (32%) | 4 | 8.4 | 313 | 238 (76%) | 35% | 20.8% |
| Forecast interval (normal), chance >= 90% | 39/237 (16%) | 3 | 5.8 | 163 | 124 (76%) | 40% | 10.9% |
| Past months' pace (spent / usual share), chance >= 65% | 84/237 (35%) | 12 | 12.8 | 467 | 383 (82%) | 33% | 33.5% |
| Past months' pace (spent / usual share), chance >= 80% | 72/237 (30%) | 8 | 11.4 | 357 | 285 (80%) | 32% | 25.0% |
| Straight-line pace (from day 5) | 140/237 (59%) | 9 | 11.3 | 1100 | 960 (87%) | 35% | 84.1% |
| Straight-line pace (every day) | 142/237 (60%) | 12 | 13.3 | 1114 | 972 (87%) | 36% | 85.1% |
| No forecast: told when over | 0/237 (0%) | 0 | 0.0 | 0 | 0 (0%) | 0% | 0.0% |

Caught early: a "likely over" warning before the day spending passed the limit. Lead time counts the days from that first warning to the day the limit was passed. A false alarm is a month warned "likely over" that ended within its limit.

## By category (the app's threshold)

| Category | Budget-months | Overspent | Caught early | Median lead (days) | False alarms |
| --- | ---: | ---: | ---: | ---: | ---: |
| rent | 96 | 0 | 0 | 0 | 0/0 |
| groceries | 96 | 23 | 21 | 19 | 35/56 |
| dining | 96 | 15 | 7 | 26 | 42/49 |
| mobile_internet | 96 | 8 | 2 | 18 | 20/22 |
| transport | 96 | 4 | 3 | 9 | 43/46 |
| health | 96 | 3 | 1 | 22 | 38/39 |
| utilities | 96 | 36 | 19 | 2 | 0/19 |
| education | 96 | 10 | 3 | 22 | 18/21 |
| clothing | 96 | 25 | 6 | 17 | 26/32 |
| personal_care | 96 | 0 | 0 | 0 | 48/48 |
| family | 96 | 39 | 5 | 12 | 3/8 |
| entertainment | 96 | 12 | 6 | 16 | 29/35 |
| charity | 93 | 32 | 0 | 0 | 0/0 |
| household | 72 | 20 | 3 | 9 | 22/25 |
| subscriptions | 56 | 8 | 8 | 6 | 0/8 |
| other | 6 | 2 | 0 | 0 | 0/0 |

## Caveats

- False alarms are high for every method because the suggested limits sit only 5% above a usual month: 609 of the 1142 months that stayed within budget still ended at 90% of the limit or more, so the outcome turns on small amounts late in the month. Counting only months that ended clearly under (below 90%) as false alarms gives the second column.
- PakLedger spends a fixed monthly budget per category spread over the month, so a heavy start is followed by a lighter end. Methods that add a usual rest-of-month to what is already spent overestimate such months; real spending is less tightly budgeted, which should help them.
- Limits here are the app's suggestions, which sit just above a usual month, so most overspends are small and late in the month. A user who sets a tighter limit gets earlier, easier warnings.
- PakLedger months are drawn from steady monthly budgets; real spending swings more, which widens the interval and makes the forecast warn later but less often wrongly.
- Fixed payments (rent, fees, family transfers) are either on or over their limit on one day, so no method can warn before them; they count as missed.
