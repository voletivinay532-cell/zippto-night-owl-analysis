# Data quality log

Every issue is detected and counted by code (`src/zippto/quality.py`), fixed in `src/zippto/cleaning.py`, and the counts before and after are produced by the pipeline run, not written by hand.

## Counts at a glance

Raw rows: **340,249** → cleaned rows: **335,647** → delivered orders in the analysis base: **316,981**.

| Issue | Before | After |
|---|---|---|
| Duplicate order rows | 340,249 raw rows; 3,702 extra rows over 336,547 distinct order ids | 336,547 rows, one per order id |
| Inconsistent city spellings | 13 distinct spellings for 4 cities: BLR, Bangalore, Bengaluru, Bombay, Gurgaon, Gurugram, Hyd, Hyderabad, Mumbai, bengaluru, gurugram, hyderabad, mumbai | 4 canonical cities; 102,359 rows rewritten |
| UTC and IST timestamps mixed in one column | 102,224 of 340,249 rows stamped in UTC (all legacy_pos); 238,025 already IST (all app) | 0 rows left in UTC; 17,710 rows change their night/day classification |
| Refunds appear as separate negative rows | 10,128 negative rows (10,128 rows with gmv < 0), ids suffixed '-R' | 0 refund rows in the delivered base; 10,128 rows used for net GMV and refund rate |
| Test orders | 917 rows flagged; 917 rows carry a customer id that is not in customers.csv, and the two sets are identical (917 rows overlap) | 0 test rows; 917 rows dropped |
| Cancelled orders | 8,793 rows | 0 in the delivered base; retained for order-share context only |
| Missing delivered_minutes | 18,921 blank rows | 0 blank rows among delivered orders |
| City disagreeing with the store or rider city | 0 order/store mismatches, 0 order/rider mismatches | 0 mismatches, so the canonical city is confirmed by two independent dimensions |
| Night orders before the night launch | 1,473 rows | 0 used in any since-launch answer; kept in the all-16-weeks count |

## Each issue in detail

### Duplicate order rows

- **Detected by:** `orders.duplicated(subset=['order_id'])`
- **Before:** 340,249 raw rows; 3,702 extra rows over 336,547 distinct order ids
- **After:** 336,547 rows, one per order id
- **Fix:** Keep one row per order_id, preferring the app row (already IST, canonical city). 1,133 of the duplicated pairs were byte-identical; the rest differed only in city spelling, timestamp format and source_system, which is the same order seen by both systems.
- **Why it matters:** Counting orders twice inflates every count, GMV and margin figure.

### Inconsistent city spellings

- **Detected by:** distinct values of `city`, then a canonical map
- **Before:** 13 distinct spellings for 4 cities: BLR, Bangalore, Bengaluru, Bombay, Gurgaon, Gurugram, Hyd, Hyderabad, Mumbai, bengaluru, gurugram, hyderabad, mumbai
- **After:** 4 canonical cities; 102,359 rows rewritten
- **Fix:** Mapped every spelling to one name (Bengaluru: Bengaluru/Bangalore/BLR/bengaluru, and so on for Mumbai/Bombay, Gurugram/Gurgaon, Hyderabad/Hyd).
- **Why it matters:** City-level ranking and the per-city margin question split one city into three or four lines.

### UTC and IST timestamps mixed in one column

- **Detected by:** trailing `Z` on `created_at`, which matches `source_system == 'legacy_pos'` exactly
- **Before:** 102,224 of 340,249 rows stamped in UTC (all legacy_pos); 238,025 already IST (all app)
- **After:** 0 rows left in UTC; 17,710 rows change their night/day classification
- **Fix:** Parsed without an offset, then added +05:30 to the UTC rows so every row sits on one IST clock. The night window is a midnight boundary, so an unconverted UTC row is misclassified roughly a third of the time.
- **Why it matters:** A UTC 19:00 order is 00:30 IST the next day: it is a night order, and in the raw data it looks like an evening day order.

### Refunds appear as separate negative rows

- **Detected by:** `status == 'REFUNDED'` and `gmv < 0`
- **Before:** 10,128 negative rows (10,128 rows with gmv < 0), ids suffixed '-R'
- **After:** 0 refund rows in the delivered base; 10,128 rows used for net GMV and refund rate
- **Fix:** Kept out of order counts, and linked back to the order they refund by stripping the '-R' suffix. Their own timestamps sit exactly [360.0] minutes after the order, so night/day and city are taken from the original order.
- **Why it matters:** Left in, refunds would count as orders with negative value and quietly shrink AOV and order counts.

### Test orders

- **Detected by:** `is_test == True`, cross-checked against `customer_id` not in customers.csv
- **Before:** 917 rows flagged; 917 rows carry a customer id that is not in customers.csv, and the two sets are identical (917 rows overlap)
- **After:** 0 test rows; 917 rows dropped
- **Fix:** Dropped every row with is_test true. The independent referential check found exactly the same rows, which is why the flag is trusted.
- **Why it matters:** Test orders carry no real revenue and would distort AOV, on-time and margin.

### Cancelled orders

- **Detected by:** `status == 'CANCELLED'`
- **Before:** 8,793 rows
- **After:** 0 in the delivered base; retained for order-share context only
- **Fix:** Excluded from every answer, because the brief asks for answers on delivered orders.
- **Why it matters:** Cancelled orders have no delivered_minutes, so including them breaks on-time and AOV.

### Missing delivered_minutes

- **Detected by:** blank `delivered_minutes`
- **Before:** 18,921 blank rows
- **After:** 0 blank rows among delivered orders
- **Fix:** No fill-in. Every blank belongs to a cancelled or refunded row, which leaves the delivered base anyway.
- **Why it matters:** Imputing a delivery time would invent on-time performance that was never observed.

### City disagreeing with the store or rider city

- **Detected by:** join to stores.csv and riders.csv on store_id and rider_id
- **Before:** 0 order/store mismatches, 0 order/rider mismatches
- **After:** 0 mismatches, so the canonical city is confirmed by two independent dimensions
- **Fix:** Nothing to fix; recorded as a validation that the city cleanup did not invent a city.
- **Why it matters:** It is the check that catches a bad alias map.

### Night orders before the night launch

- **Detected by:** 00:00-04:00 IST rows dated before 28 Sep 2026
- **Before:** 1,473 rows
- **After:** 0 used in any since-launch answer; kept in the all-16-weeks count
- **Fix:** Kept. The brief scopes night questions to since-launch, and question 1 covers all 16 weeks, so nothing is dropped, but nothing pre-launch leaks into the night answers either.
- **Why it matters:** These rows would otherwise contradict the 'night launched in week 9' premise and inflate night share.
