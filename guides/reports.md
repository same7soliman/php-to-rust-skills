# Reports, money and dates

A shop closes its daily ledger at local midnight. The sample report includes the start of a day and excludes the start of the next day. It groups amounts by currency and prints rows in timestamp order, breaking ties by invoice ID.

## Reconcile a small ledger by hand

Use a fixed offset of UTC+02:00 for this first case. The reporting date is 2026-06-02. Store amounts as integer minor units.

| Invoice | UTC timestamp | Currency | Amount | Included |
| --- | --- | --- | ---: | --- |
| A | 2026-06-01 21:59:59 | EUR | 500 | No |
| C | 2026-06-01 22:00:00 | EUR | 101 | Yes |
| B | 2026-06-01 22:00:00 | EUR | 205 | Yes |
| D | 2026-06-02 10:00:00 | EUR | -50 | Yes |
| E | 2026-06-02 21:59:59 | USD | 90 | Yes |
| F | 2026-06-02 22:00:00 | EUR | 700 | No |

Expect B, C, D, E in order, with EUR 256 and USD 90 in minor units. Repeat with a page size of one. Collect the full sequence to detect a skipped row at the timestamp tie.

## Isolate rounding

Two separate five-cent items have a 10% fee. Under a half-up rule, rounding each fee to a cent gives two cents total. Rounding once on the combined amount gives one cent. Capture which stage PHP rounds at, the rounding mode and the treatment of refunds. Keep intermediate values exact.

If counts differ, compare included IDs before investigating sums. If only totals differ, examine joins, currency grouping and rounding. If differences appear at seasonal clock changes, calculate both local midnights in the business time zone independently and inspect their UTC instants. Repeat with an empty day to check whether a zero row or no row is expected.
