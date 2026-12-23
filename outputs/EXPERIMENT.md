# Experiment readout: free delivery at night

Design as supplied: every customer is assigned to `free_delivery` or `control` on 2026-09-28, the night launch date. Night orders per assigned user is the headline metric the brief asks for; the rest of this note is the check that the number can be believed.

## 1. Is the randomisation sound?

| group | assigned users | pre-launch orders | pre-launch orders per user | pre-launch AOV | pre-launch night share |
|---|---|---|---|---|---|
| free_delivery | 21,098 | 75,977 | 3.60 | 549.41 | 0.01 |
| control | 20,902 | 75,297 | 3.60 | 552.00 | 0.01 |

Group sizes differ by 0.94% (21,098 against 20,902), which is expected from a coin flip over 42,000 users. Assignment happened on a single date (2026-09-28), so there is no staggered rollout to confound the comparison.

Three checks pass:

- **Pre-period behaviour is balanced.** Before launch the two groups look the same on orders per user (3.6011 against 3.6024), AOV (₹549.41 against ₹552.00) and night share (0.0095 against 0.0098).
- **City mix is balanced.** Chi-square on the 2×4 city table gives 2.406 on 3 degrees of freedom, p = 0.662. No evidence of an imbalanced mix.
- **Coverage is complete.** Every customer in the assignment file appears in customers.csv, and every order's customer is assigned, so nobody sits outside the experiment.

## 2. What did it do?

| metric | free delivery | control | difference | 95% CI | relative lift | relative 95% CI | p-value | test |
|---|---|---|---|---|---|---|---|---|
| Conversion (share of assigned users with a night order) | +21.53 pp | +21.18 pp | +0.35 pp | -0.43 pp to +1.14 pp | 1.67% | -2.03% to 5.37% | 3.77e-01 | two-proportion z-test (pooled SE), 95% CI on the difference |
| Night orders per assigned user | 0.7467 | 0.6501 | 0.0966 | 0.0670 to 0.1262 | 14.85% | 10.30% to 19.41% | 1.64e-10 | Welch t statistic, normal approximation (n > 20,000 per arm) |
| AOV on night orders | ₹475.54 | ₹474.54 | ₹0.99 | ₹-4.19 to ₹6.18 | 0.21% | -0.88% to 1.30% | 7.07e-01 | Welch t statistic, normal approximation (n > 20,000 per arm) |
| Contribution per assigned user | ₹27.82 | ₹40.30 | ₹-12.48 | ₹-14.16 to ₹-10.80 | -30.96% | -35.13% to -26.80% | 4.11e-48 | Welch t statistic, normal approximation (n > 20,000 per arm) |

Free delivery lifted night orders per assigned user from 0.6501 to 0.7467, a relative lift of **14.85%** (95% CI 10.30% to 19.41%, p = 1.6e-10). Conversion did not move: 21.18% of control users placed a night order against 21.53% of treated users, a difference of +0.35 percentage points (p = 0.38), which is not distinguishable from zero.

The lift is not a bigger basket and it is barely more people: conversion is flat, so the extra orders come from customers who were already ordering at night. Night AOV is ₹475.54 against ₹474.54, a difference of ₹0.99 (95% CI ₹-4.19 to ₹6.18, p = 0.71). It is more orders from more people.

Margin per assigned user moves the other way: ₹27.82 against ₹40.30, a change of ₹-12.48 (-30.96%, 95% CI ₹-14.16 to ₹-10.80, p = 4.1e-48). This is contribution before the night store cost, which the experiment does not move: the store cost is per store-night, the same bill whether one order arrives or twenty.

That is the whole story of the experiment, so it is worth being explicit about the arithmetic. The waiver costs ₹24.73 of contribution on every night order (₹61.99 in control against ₹37.26 with the fee waived), and it bought 0.0966 extra orders per user. To pay for itself the waiver would need a lift of **66.4%**; it delivered **14.85%**.

## 3. Is there a novelty effect?

| week | free orders | control orders | free orders/user | control orders/user | lift | lift 95% CI low | lift 95% CI high |
|---|---|---|---|---|---|---|---|
| 9 | 2,287 | 1,659 | 0.1084 | 0.0794 | 36.57% | 30.25% | 42.89% |
| 10 | 2,117 | 1,649 | 0.1003 | 0.0789 | 27.19% | 20.75% | 33.63% |
| 11 | 2,012 | 1,779 | 0.0954 | 0.0851 | 12.05% | 5.67% | 18.43% |
| 12 | 1,908 | 1,652 | 0.0904 | 0.0790 | 14.42% | 7.84% | 21.01% |
| 13 | 1,863 | 1,675 | 0.0883 | 0.0801 | 10.19% | 3.59% | 16.79% |
| 14 | 1,934 | 1,703 | 0.0917 | 0.0815 | 12.51% | 6.00% | 19.02% |
| 15 | 1,856 | 1,711 | 0.0880 | 0.0819 | 7.47% | 0.90% | 14.04% |
| 16 | 1,777 | 1,761 | 0.0842 | 0.0843 | -0.03% | -6.62% | 6.56% |

Regressing the weekly lift on the week index gives a slope of -4.26 percentage points per week (95% CI -5.88 to -2.63, p = 0.00). The average lift in the first two weeks is 31.88% and in the last two weeks 3.72%.

That is a statistically detectable decay: part of the early lift is novelty, and the steady-state effect is smaller than the headline number.

## 4. What this means for the decision

The treatment works as a demand lever and fails as a business case. It lifts night orders per user by 14.85% and does not change the basket, but at 66.4% needed against 14.85% delivered it destroys ₹12.48 of contribution per user, 31% of the control margin. Combined with the night store cost in UNIT_ECONOMICS.md, the free-delivery offer as run makes the night operation worse, not better: it adds orders that are already loss-making at the order level and gives away the fee on the orders that would have come anyway.
