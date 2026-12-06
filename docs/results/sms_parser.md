# SMS round trip on PakLedger

PakLedger renders every bank and wallet event of the four personas as an SMS alert; `finai.ingestion.sms.read_sms` reads it back. A message counts when amount, date and direction all match the true event. Regenerate with `python -m finai.evaluation sms`.

- Messages: 8107
- Amount, date and direction exact: **8107 (100.0%)**
- Payee name found in the merchant field: 91.1%
- Account last four digits found: 58.1% (wallet alerts carry no account number)

| Institution | Exact | Messages |
| --- | ---: | ---: |
| Easypaisa | 484 | 484 |
| HBL | 1588 | 1588 |
| JazzCash | 2007 | 2007 |
| MCB | 1366 | 1366 |
| Meezan Bank | 497 | 497 |
| SadaPay | 902 | 902 |
| UBL | 1263 | 1263 |

These SMS are synthetic: the formats imitate real alerts but were written for PakLedger, so this measures the parser against known variation, not against real bank traffic (see ADR 0003).
