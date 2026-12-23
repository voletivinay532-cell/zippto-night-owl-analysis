# Night demand: four-week forecast

Bonus item. Holt's linear trend on the weekly night-order totals since launch, smoothing constants picked by grid search on one-step error (alpha = 0.90, beta = 0.60, RMSE 60 orders a week). Intervals come from the residual scale.

## Actual night orders since launch

| week | night_orders |
|---|---|
| 9 | 3,946 |
| 10 | 3,766 |
| 11 | 3,791 |
| 12 | 3,560 |
| 13 | 3,538 |
| 14 | 3,637 |
| 15 | 3,567 |
| 16 | 3,538 |

## Forecast

| week | forecast_night_orders | low_95 | high_95 |
|---|---|---|---|
| 17.00 | 3,512 | 3,395 | 3,629 |
| 18.00 | 3,484 | 3,319 | 3,650 |
| 19.00 | 3,456 | 3,254 | 3,659 |
| 20.00 | 3,429 | 3,195 | 3,662 |

Read this as a trend continuation, not a prediction with a business behind it: eight weekly points, no seasonality, and a launch spike inside the window. It is enough to say night demand is flat to slightly falling rather than growing, which is the fact that matters for whether volume will ever carry the store cost.
