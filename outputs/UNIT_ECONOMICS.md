# Unit economics

The ladder, per delivered order since launch:

```
GMV
  less discount
  = net revenue   (22% of (GMV - discount) + delivery fee)
  less rider cost (from cost_rider_by_hour.csv, by IST hour)
  less packaging  (Rs 7.00 per order)
  less store cost (Rs 2,300 per night-enabled store per night, night only)
  = contribution margin
```

Night store cost totals **₹2,060,800.00**: 16 night-enabled stores × 56 nights since launch × ₹2,300, charged in full including store-nights that took no orders.

## Night against day, per order

| slice | orders | gmv_per_order | net_revenue_per_order | rider_per_order | packaging_per_order | store_per_order | contribution_per_order | contribution_total |
|---|---|---|---|---|---|---|---|---|
| night (00-03) | 29,343 | 475.08 | 113.71 | 58.00 | 7.00 | 70.23 | -21.52 | -631,513 |
| day (04-23) | 144,383 | 575.30 | 138.99 | 34.81 | 7.00 | 0.00 | 97.17 | 14,030,314 |
| all | 173,726 | 558.37 | 134.72 | 38.73 | 7.00 | 11.86 | 77.13 | 13,398,800 |

## By hour band, per order

| slice | orders | gmv_per_order | net_revenue_per_order | rider_per_order | packaging_per_order | store_per_order | contribution_per_order | contribution_total |
|---|---|---|---|---|---|---|---|---|
| 00-03 night | 29,343 | 475.08 | 113.71 | 58.00 | 7.00 | 70.23 | -21.52 | -631,513 |
| 06-09 | 14,529 | 573.72 | 138.65 | 34.00 | 7.00 | 0.00 | 97.65 | 1,418,762 |
| 10-13 | 31,949 | 576.99 | 139.37 | 34.00 | 7.00 | 0.00 | 98.37 | 3,142,741 |
| 14-17 | 33,701 | 575.63 | 139.07 | 34.00 | 7.00 | 0.00 | 98.07 | 3,304,907 |
| 18-21 | 49,548 | 574.40 | 138.77 | 34.00 | 7.00 | 0.00 | 97.77 | 4,844,532 |
| 22-23 | 14,656 | 575.48 | 139.02 | 42.00 | 7.00 | 0.00 | 90.02 | 1,319,373 |

## By city, per order

| slice | orders | gmv_per_order | net_revenue_per_order | rider_per_order | packaging_per_order | store_per_order | contribution_per_order | contribution_total |
|---|---|---|---|---|---|---|---|---|
| Bengaluru day | 48,679 | 574.42 | 138.80 | 34.81 | 7.00 | 0.00 | 96.98 | 4,721,095 |
| Bengaluru night | 10,070 | 477.32 | 114.39 | 58.00 | 7.00 | 51.16 | -1.77 | -17,816 |
| Gurugram day | 25,770 | 577.50 | 139.44 | 34.81 | 7.00 | 0.00 | 97.63 | 2,515,802 |
| Gurugram night | 5,239 | 471.39 | 112.68 | 58.00 | 7.00 | 98.34 | -50.65 | -265,380 |
| Hyderabad day | 25,581 | 575.15 | 138.94 | 34.80 | 7.00 | 0.00 | 97.14 | 2,484,849 |
| Hyderabad night | 5,061 | 478.21 | 114.65 | 58.00 | 7.00 | 101.80 | -52.14 | -263,896 |
| Mumbai day | 44,353 | 575.08 | 138.96 | 34.82 | 7.00 | 0.00 | 97.14 | 4,308,567 |
| Mumbai night | 8,973 | 472.94 | 113.01 | 58.00 | 7.00 | 57.42 | -9.41 | -84,422 |

## City summary, night only

| city | night_orders | day_orders | night_aov | night_cm_per_order | day_cm_per_order | night_cm_total | night_store_cost |
|---|---|---|---|---|---|---|---|
| Hyderabad | 5,061 | 25,581 | 478.21 | -52.14 | 97.14 | -263,896 | 515,200 |
| Gurugram | 5,239 | 25,770 | 471.39 | -50.65 | 97.63 | -265,380 | 515,200 |
| Mumbai | 8,973 | 44,353 | 472.94 | -9.41 | 97.14 | -84,422 | 515,200 |
| Bengaluru | 10,070 | 48,679 | 477.32 | -1.77 | 96.98 | -17,816 | 515,200 |

## How much night volume each city needs to pay for its own stores

| city | night_orders | night_orders_per_night | pre_store_cm_per_order | night_store_cost | orders_needed_to_cover | multiple_of_current |
|---|---|---|---|---|---|---|
| Bengaluru | 10,070 | 179.8 | 49.39 | 515,200 | 10,431 | 1.04 |
| Mumbai | 8,973 | 160.2 | 48.01 | 515,200 | 10,731 | 1.20 |
| Hyderabad | 5,061 | 90.4 | 49.65 | 515,200 | 10,376 | 2.05 |
| Gurugram | 5,239 | 93.6 | 47.68 | 515,200 | 10,804 | 2.06 |

Every city carries four night-enabled stores, so every city has roughly the same bill to cover and the difference between them is demand density. Bengaluru is closest to covering its own night bill; Hyderabad and Gurugram would each have to more than double night orders to get there.

## Are night orders margin-positive?

No. Night orders lose **₹21.52 per order** (₹-631,513.43 across 29,343 night orders), while day orders earn ₹97.17 per order.

Split the loss in two. Before the night store cost, a night order earns **₹48.71** of contribution, which is positive but less than half the day figure (₹97.17), because night riders cost ₹58 an order against ₹35 and the night basket is smaller (₹475 against ₹575). The remaining ₹70.23 per order is the fixed night store cost, and that is what turns a thin positive into a loss.

So the night operation is not broken at the order level; it is under-loaded. At today's basket and cost it would need 1.44× the night orders it has now (about 44% more) just to cover the night store cost, and then it breaks even rather than earning.