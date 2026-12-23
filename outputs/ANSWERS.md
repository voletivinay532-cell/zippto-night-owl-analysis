# Answers

Every number below is computed from the downloaded dataset by `src/zippto/`, on cleaned delivered orders. The query column holds the expression that produced the answer; the same expression runs in `python -m zippto.pipeline`.

Definitions used throughout: **night** = placed 00:00-04:00 IST, everything else day; **since launch** = placed on or after 28 September 2026, 00:00 IST.

| # | Question | Answer | Query |
|---|---|---|---|
| 1 | How many delivered orders are there after cleaning (all 16 weeks)? | **316,981 delivered orders** | <code>orders = drop_duplicates(raw, 'order_id')<br>orders = orders[orders.is_test == False]<br>delivered = orders[orders.status == 'DELIVERED']<br>len(delivered)</code> |
| 2 | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | **Bengaluru ₹32,123,771.74 > Mumbai ₹29,164,027.49 > Gurugram ₹17,017,372.66 > Hyderabad ₹16,815,852.52** | <code>d = delivered[delivered.since_launch]<br>gross  = d.groupby('city').gmv.sum()<br>refund = -refunds[refunds.base_since_launch].groupby('base_city').gmv.sum()<br>(gross - refund).sort_values(ascending=False)</code> |
| 3 | What share of orders since launch are night orders (%)? | **16.89% (29,343 of 173,726 delivered orders since launch)** | <code>d = delivered[delivered.since_launch]<br>d.is_night.mean() * 100   # night = 00:00-04:00 IST</code> |
| 4 | What is the average order value (GMV) of night orders and of day orders since launch? | **Night ₹475.08 · Day ₹575.30** | <code>d = delivered[delivered.since_launch]<br>d.groupby('is_night').gmv.mean()</code> |
| 5 | What is the on-time % (delivered within the promised minutes) for night and for day orders since launch? | **Night 80.31% · Day 66.58%** | <code>d = delivered[delivered.since_launch]<br>d['on_time'] = d.delivered_minutes <= d.promised_minutes<br>d.groupby('is_night').on_time.mean() * 100</code> |
| 6 | What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders)? | **Night -₹21.52 · Day ₹97.17** | <code>d['net_revenue'] = 0.22 * (d.gmv - d.discount) + d.delivery_fee<br>d['rider_cost']  = d.hour_ist.map(rider_cost_by_hour)<br>night_store_cost = 2300 * 16 night-enabled stores * nights_since_launch<br>cm = net_revenue - rider_cost - 7.0 [- night_store_cost for night]<br>cm.groupby('is_night').sum() / orders_per_segment</code> |
| 7 | Which city has the most negative contribution margin per night order? | **Hyderabad: -₹52.14 per night order** | <code>night = d[d.is_night]<br>store_cost = 2300 * night_stores_in_city * nights_since_launch<br>(night.groupby('city').contribution_before_store.sum() - store_cost) / night.groupby('city').size()</code> |
| 8 | What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more? | **85.72% (7,687 of 8,968 night customers)** | <code>night = delivered[delivered.since_launch & delivered.is_night]<br>per_customer = night.groupby('customer_id').size()<br>(per_customer >= 2).mean() * 100</code> |
| 9 | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | **Night 2.72% · Day 1.81%** | <code>gmv      = delivered[delivered.since_launch].groupby('is_night').gmv.sum()<br>refunded = -refunds[refunds.base_since_launch].groupby('base_is_night').gmv.sum()<br>refunded / gmv * 100</code> |
| 10 | How many duplicate order rows did you remove? | **3,702 duplicate rows (3,702 order ids captured twice; 1,133 of the pairs were byte-identical)** | <code>raw.duplicated(subset=['order_id']).sum()   # extra rows for the same order<br>raw.duplicated().sum()                      # identical in every column</code> |
| 11 | How many raw rows have timestamps stamped in UTC? | **102,224 raw rows** | <code>raw.created_at.str.endswith('Z').sum()<br># equivalently: (raw.source_system == 'legacy_pos').sum()</code> |
| 12 | Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift? | **Free delivery 0.7467 · Control 0.6501 · lift 14.85%** | <code>users  = experiment.groupby('experiment_group').size()<br>orders = delivered[delivered.since_launch & delivered.is_night].merge(experiment, on='customer_id').groupby('experiment_group').size()<br>per_user = orders / users<br>lift = per_user['free_delivery'] / per_user['control'] - 1</code> |

## Detail and interpretations

### Q1. How many delivered orders are there after cleaning (all 16 weeks)?

**Answer: 316,981 delivered orders**

From 340,249 raw rows: 3,702 duplicate rows removed, 900 test orders dropped, 8,661 cancelled and 10,005 refund rows excluded from the delivered base.

### Q2. What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.

**Answer: Bengaluru ₹32,123,771.74 > Mumbai ₹29,164,027.49 > Gurugram ₹17,017,372.66 > Hyderabad ₹16,815,852.52**

Refunds are separate negative rows; each one is attributed to the city of the order it refunds, not to the city field on the refund row.

| city | gmv | refunds | net_gmv | orders |
|---|---|---|---|---|
| Bengaluru | 32,768,928.70 | 645,156.96 | 32,123,771.74 | 58,749 |
| Mumbai | 29,750,190.00 | 586,162.51 | 29,164,027.49 | 53,326 |
| Gurugram | 17,351,666.92 | 334,294.26 | 17,017,372.66 | 31,009 |
| Hyderabad | 17,133,019.82 | 317,167.30 | 16,815,852.52 | 30,642 |

### Q3. What share of orders since launch are night orders (%)?

**Answer: 16.89% (29,343 of 173,726 delivered orders since launch)**

### Q4. What is the average order value (GMV) of night orders and of day orders since launch?

**Answer: Night ₹475.08 · Day ₹575.30**

GMV is the gross value before discounts, as the brief defines it (29,343 night orders, 144,383 day orders).

### Q5. What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?

**Answer: Night 80.31% · Day 66.58%**

### Q6. What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider, packaging and night store cost, including store-nights with no orders)?

**Answer: Night -₹21.52 · Day ₹97.17**

Night store cost is ₹2,060,800.00: 16 night-enabled stores × 56 nights since launch × ₹2,300, charged in full including store-nights with no orders. Refunds are not netted out of revenue here (see the note under the table).

| segment | orders | net_revenue | rider_cost | packaging_cost | night_store_cost | contribution | per_order |
|---|---|---|---|---|---|---|---|
| night | 29,343 | 3,336,581.57 | 1,701,894.00 | 205,401.00 | 2,060,800.00 | -631,513.43 | -21.52 |
| day | 144,383 | 20,067,264.76 | 5,026,270.00 | 1,010,681.00 | 0.00 | 14,030,313.76 | 97.17 |

### Q7. Which city has the most negative contribution margin per night order?

**Answer: Hyderabad: -₹52.14 per night order**

Each city has 4 night-enabled stores, so the per-order store charge falls hardest on the cities with the fewest night orders.

| city | night_orders | night_store_cost | contribution | per_night_order |
|---|---|---|---|---|
| Hyderabad | 5,061 | 515,200.00 | -263,896.17 | -52.14 |
| Gurugram | 5,239 | 515,200.00 | -265,379.95 | -50.65 |
| Mumbai | 8,973 | 515,200.00 | -84,421.58 | -9.41 |
| Bengaluru | 10,070 | 515,200.00 | -17,815.72 | -1.77 |

### Q8. What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?

**Answer: 85.72% (7,687 of 8,968 night customers)**

Counts delivered night orders only; a customer who ordered once and was refunded still counts as having placed the order.

### Q9. What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?

**Answer: Night 2.72% · Day 1.81%**

The refund row's own timestamp sits 6 hours after the order, so night/day is taken from the original order; using the refund row's own time would label every refund 'day' and hide the difference.

| segment | gmv | refunded_gmv | refund_rate_pct |
|---|---|---|---|
| night | 13,940,154.26 | 378,998.28 | 2.72 |
| day | 83,063,651.18 | 1,503,782.75 | 1.81 |

### Q10. How many duplicate order rows did you remove?

**Answer: 3,702 duplicate rows (3,702 order ids captured twice; 1,133 of the pairs were byte-identical)**

Rule: one row per order_id. Every duplicated pair is the same order captured by both systems, identical except the city spelling, the timestamp format and source_system; the app row (already IST, canonical city) is the one kept.

### Q11. How many raw rows have timestamps stamped in UTC?

**Answer: 102,224 raw rows**

Every legacy_pos row is stamped in UTC with a trailing Z; every app row is already IST. UTC rows are shifted +05:30 before any hour-based calculation. This is the raw count, before duplicate removal.

### Q12. Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?

**Answer: Free delivery 0.7467 · Control 0.6501 · lift 14.85%**

Denominator is every assigned user in the group, including those who never ordered; numerator is delivered night orders placed since launch. Every customer in the experiment file is assigned, and every order's customer is in it.

| experiment_group | assigned_users | night_orders | night_orders_per_user |
|---|---|---|---|
| control | 20,902 | 13,589 | 0.65 |
| free_delivery | 21,098 | 15,754 | 0.75 |

## Where the questions were ambiguous

- **Q3, what counts as an order.** The answer uses delivered orders since launch, the base every other question uses. Counting every placed order since launch, cancelled ones included, gives 17.40% instead of 16.89%.
- **Q6, refunds.** The brief defines net revenue as 22% of (GMV − discount) plus the delivery fee, and does not net refunds, so the table keeps them out. Netting the refunded GMV out of revenue instead gives night -₹24.36 and day ₹94.88 per order: the verdict does not change, the night loss is slightly larger.
- **Q6, how many nights to charge.** Night store cost covers 56 nights, from launch to the last delivered order. A handful of rows carry timestamps into the early hours of 23 November from the UTC-stamped legacy system, with no delivered order among them; charging that night too would add ₹36,800.00 and move night margin to -₹22.78 per order.
- **Q7, how store cost is attributed.** Each city pays for its own 4 night-enabled stores, which is the honest reading of a per-store cost sheet and is what makes the answer Hyderabad. Charging every night order the same share of the whole bill instead (₹70.23 per order) compresses the spread to about ₹2 a city and puts Hyderabad last rather than first: Gurugram -₹22.55, Mumbai -₹22.22, Bengaluru -₹20.84, Hyderabad -₹20.58. That version answers a different question, how the cities compare on order-level economics, and it hides the store-count effect, which is the one a CFO can act on.
- **Q10, what counts as a duplicate.** 3,702 rows disappear because they repeat an order id. 1,133 of the pairs are identical in every column; the rest are the same order captured by both the app and the legacy POS, differing only in city spelling, timestamp format and source system. If only byte-identical rows counted, the answer would be 1,133.
- **Q11, which row count.** 102,224 is the raw count the question asks for. After duplicate removal the same rows number 100,118.
- **Q12, the denominator.** Every assigned user counts, including those who ordered nothing since launch, which is what 'per assigned user' means. Restricting to users who placed at least one order since launch gives 0.8343 against 0.7268, a lift of 14.80% rather than 14.85%.
- **Q8, a refunded night order.** A customer whose only night order was later refunded still counts as having placed it, because the question asks about orders placed. Counting only orders that stuck would lower the repeat rate by under a percentage point.
