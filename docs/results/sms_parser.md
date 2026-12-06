# SMS round trip on PakLedger

PakLedger renders every bank and wallet event of the four personas as an SMS alert; `finai.ingestion.sms.read_sms` reads it back. A message counts when amount, date and direction all match the true event. Regenerate with `python -m finai.evaluation sms`.

- Messages: 7946
- Amount, date and direction exact: **7946 (100.0%)**
- Payee name found in the merchant field: 90.6%
- Account last four digits found: 58.6% (wallet alerts carry no account number)

| Institution | Exact | Messages |
| --- | ---: | ---: |
| Easypaisa | 464 | 464 |
| HBL | 1609 | 1609 |
| JazzCash | 1826 | 1826 |
| MCB | 1417 | 1417 |
| Meezan Bank | 445 | 445 |
| SadaPay | 998 | 998 |
| UBL | 1187 | 1187 |

These SMS are synthetic: the formats imitate real alerts but were written for PakLedger, so this measures the parser against known variation, not against real bank traffic (see ADR 0003).
