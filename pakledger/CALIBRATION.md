# PakLedger calibration

PakLedger budgets each persona's monthly consumption with the household consumption
shares of the Household Integrated Economic Survey (HIES) 2024-25, Pakistan Bureau of
Statistics. `python -m pakledger calibrate` regenerates every persona and checks the
generated shares against the targets below (pass: within 3 percentage points per group).

## National shares (HIES 2024-25, share of household consumption expenditure)

| HIES group (COICOP) | Share | Status | FinAI categories |
| --- | ---: | --- | --- |
| Food and non-alcoholic beverages | 36.72% | measured | groceries |
| Housing, water, electricity, gas and other fuels | 25.72% | measured | rent, utilities |
| Restaurants and hotels | 6.63% | measured | dining |
| Clothing and footwear | 6.28% | measured | clothing |
| Transport | 6.21% | measured | transport |
| Health | 3.34% | measured, one secondary source | health |
| Education | 2.48% | measured, one secondary source | education |
| Communication | 2.60% | **assumption** | mobile_internet |
| Furnishings and household equipment | 4.00% | **assumption** | household |
| Recreation and culture | 1.20% | **assumption** | entertainment, subscriptions |
| Miscellaneous goods and services | 4.82% | **assumption** | personal_care |

Sources: PBS, *HIES 2024-25 Report* (pbs.gov.pk, `HIES-2024-25-Report-Final-1.pdf`); press
summaries of the release (Khaleej Times, pakera.pk, WealthPK/INP) for food 36.72%, housing
25.72%, restaurants 6.63%, clothing 6.28%, transport 6.21%. Health 3.34% and education 2.48%
were found in one secondary source only. **Check all seven against the COICOP table of the PBS
report before quoting them in the FYP report.**

**Assumption:** the remaining 12.6% is split across communication, furnishings, recreation and
miscellaneous by judgement, because the sources above did not list those groups. Replace them
with the PBS table values when available; only `HIES_GROUPS` in `pakledger/calibration.py` changes.

## Persona tilts (all assumptions)

National averages describe a whole household. Each persona multiplies the group shares
by a tilt and renormalises to 100%. Groups not listed keep a tilt of 1.

| Persona | Monthly spend (PKR) | Tilts | Rent part of housing |
| --- | ---: | --- | ---: |
| Student, Islamabad (allowance + tutoring) | 30,000 | food 0.45, restaurants 3, housing 0.8, transport 1.4, education 3, communication 2, recreation 3, health 0.6, furnishings 0.2, misc 0.6 | 85% (hostel) |
| Salaried professional, Islamabad | 118,000 | food 0.6, restaurants 2, housing 1.1, transport 1.5, recreation 4, communication 1.2, education 0.3, furnishings 0.8, misc 0.8 | 72% |
| Family household, Lahore (one earner, two children in school) | 128,000 | education 3.5, restaurants 0.7, recreation 0.8 | 55% |
| Freelancer, Karachi (foreign income via Payoneer/IBFT) | 125,000 | food 0.7, restaurants 1.8, communication 2, recreation 6.5, transport 1.2, education 0.6 | 65% |

The family persona is the closest to the national average and keeps most HIES shares as they are.

## What is calibrated and what is not

- Calibrated: debit spending in the consumption categories above, anomalies left out, over a
  calendar year (seasonal effects average out: electricity is higher in summer, gas in winter,
  groceries in Ramadan, clothing before Eid).
- Not calibrated (outside HIES consumption): family transfers, charity and zakat, transfers
  between own accounts, ATM cash withdrawals (the cash itself is spent in the categories above),
  bank fees, income.
- Housing in HIES includes imputed rent of owner-occupiers; all four personas rent, so the
  housing share is paid as rent plus utility bills.

## Last check

`python -m pakledger calibrate --seeds 1-5`, calendar year 2025: all 4 personas x 5 seeds pass,
11 of 11 groups within 3 percentage points.
