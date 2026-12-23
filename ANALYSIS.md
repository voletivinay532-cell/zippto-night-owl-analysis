# What the numbers mean

The twelve answers are in [ANSWERS.md](ANSWERS.md). This is the argument that follows from them.

## Night is a small share of orders and a large share of the problem

Since launch, 173,726 delivered orders, of which 29,343 (16.89%) were placed between 00:00 and 04:00 IST. Night brings 14.37% of GMV and loses ₹21.52 per order. Day earns ₹97.17. Across the eight weeks that is **-₹631,513 of night contribution against ₹14,030,314 of day contribution**.

The instinct is to say the night basket is too small. It is smaller, ₹475.08 against ₹575.30, but that is not the gap. The gap is cost structure: night riders cost ₹58 an order against ₹34 for most of the day, packaging is the same ₹7, and then there is a fixed ₹2,060,800 bill for 16 night-enabled stores over 56 nights. Before that bill, a night order still earns ₹48.71. After it, every night order loses money.

So the question is not "are night orders worth taking". At ₹48.71 of contribution each, yes, if the store is already open. The question is "how many night orders does it take to justify opening the store", and the answer is about 10,400 to 10,800 per city over these eight weeks. Bengaluru does 10,070 and is essentially there. Hyderabad does 5,061.

## The loss is concentrated in two cities

| City | Night orders | Night CM per order | Night orders needed to cover its own bill |
|---|---|---|---|
| Bengaluru | 10,070 | -₹1.77 | 10,431 |
| Mumbai | 8,973 | -₹9.41 | 10,731 |
| Hyderabad | 5,061 | -₹52.14 | 10,376 |
| Gurugram | 5,239 | -₹50.65 | 10,804 |

Every city carries four night-enabled stores, so every city has the same bill to cover. The difference is demand density: about 45 night orders per store per night in Bengaluru, 23 in Hyderabad. Hyderabad and Gurugram are not badly run, they are thinly traded, and no amount of operational polish closes a 2x volume gap.

Stopping the night shift at those eight stores saves ₹1,030,400 and forgoes ₹501,074 of contribution: **+₹529,326 over the eight weeks**, about ₹66,000 a week, with the stores still trading during the day.

## The customers are not the problem

85.72% of the 8,968 customers who ordered at night since launch ordered twice or more, averaging 3.27 night orders in eight weeks. This is a habitual cohort, not a trial. Whatever is wrong with the night business, it is not that people try it once and leave.

One assumption worth killing while we are here: night customers are not bigger day customers. They place 3.44 day orders per user against 3.97 for everyone else, at the same ₹574.72 average basket. There is no daytime halo to protect, which removes the strongest argument for subsidising night service in thin cities.

## Free delivery works as marketing and fails as economics

The experiment is clean. 21,098 users in free delivery against 20,902 in control, assigned on one date, balanced on pre-launch orders per user (3.6011 against 3.6024), pre-launch AOV (₹549.41 against ₹552.00) and city mix (chi-square 2.41 on 3 degrees of freedom, p = 0.66).

It moved frequency and not much else:

- Night orders per assigned user **0.7467 against 0.6501, +14.85%** (95% CI 10.30% to 19.41%, p = 1.6e-10).
- Conversion, the share of users who ordered at night at all, **21.53% against 21.18%**, +0.35 percentage points, p = 0.38. Not significant. The extra orders come from existing night customers ordering more often.
- AOV **₹475.54 against ₹474.54**, p = 0.71. The basket did not change.
- Contribution per assigned user **₹27.82 against ₹40.30, -₹12.48 (-31%, p = 4.1e-48)**.

The arithmetic is unforgiving. Waiving the fee costs ₹24.73 of contribution on every night order. It bought 0.0966 extra orders per user. Paying for itself needed a 66.4% lift; it delivered 14.85%. And the lift is not durable: 36.57% in launch week, 27.19%, 12.05%, then single digits, and -0.03% by week 16, a trend of -4.26 percentage points a week (95% CI -5.88 to -2.63, p < 0.01). The steady-state effect is close to zero.

## Demand is not going to bail the operation out

Weekly night orders since launch: 3,946, 3,766, 3,791, 3,560, 3,538, 3,637, 3,567, 3,538. Flat to slightly falling. A four-week forecast continues that at 3,512, 3,484, 3,456 and 3,429 orders a week, with 95% intervals of roughly ±120 to ±230.

Nothing in this series turns 5,061 orders into 10,376. If the night operation is to make money in Hyderabad, it needs either half the store network or a demand intervention much stronger than free delivery, and the experiment says free delivery is not that intervention.

## The decision this supports

1. **Keep night in Bengaluru and Mumbai**, where the operation is within 4% and 20% of covering its own bill, and where density is highest.
2. **Stop the night shift at the eight stores in Hyderabad and Gurugram**, and re-open when night orders per store per night pass roughly 45, the level Bengaluru already runs at. Expected saving about ₹66,000 a week.
3. **Do not extend free delivery.** It is a demand tool that costs more than the demand is worth, and its effect fades within eight weeks.
4. **Do not read the 85.7% repeat rate as proof of product-market fit.** It says the customers who try night stay. It does not say there are enough of them.

## What this analysis cannot say

Whether the customers in Hyderabad and Gurugram who use night would churn from day as well, what a night customer is worth beyond eight weeks, whether rider cost per order is a wage or a capacity constraint, and how any of this behaves in a festival quarter. Those need data this dataset does not carry.
