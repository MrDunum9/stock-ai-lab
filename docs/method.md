# Research design

## Inputs and timing

The shared range begins at the latest first observation and ends at the earliest last observation. The union of session dates in that range defines cuts at one half, two thirds and five sixths of the calendar. Each instrument uses its own observed bars inside those bounds. Bars are never forward-filled. Missing sessions can shift execution dates between assets.

The first half supplies the initial training history. Each subsequent block is evaluated once, in order. Training expands at the next block. At the start of a block we trim at most four rows to fit complete five-session trades ending on the last observed close. This is an offline calendar convention. Changing the sample end can change the trading grid.

For a signal after the close of session *t*, the gross return is

```text
close[t + 5] / open[t + 1] - 1
```

The target is one for a strictly positive return and zero otherwise. Rows with unsettled outcomes are excluded. At the first forecast row *s*, the last possible training signal is *s − 6*. Its exit is *s − 1*. No outcome from the forecast period can enter training. The first 19 rows are used for indicator warm-up.

## Features and estimates

Each model uses one- and five-session momentum, distance to the 5- and 20-session close averages, ten-session sample volatility of daily returns, one-session relative volume change, and the high-low range divided by close. Standardization is fitted on the training rows of each asset and window. The output is a model estimate, with no additional probability calibration.

Daily diagnostic scores include accuracy at 0.5 and the Brier score, the mean squared error against the binary target. The base rate is the positive fraction in the same training rows. Adjacent daily outcomes overlap. Do not treat them as independent observations for statistical inference.

## Rules and execution

A model enters at probability 0.5 or higher. Blend averages the selected probabilities. MA120 enters when close exceeds the 120-session mean. Blend + MA120 requires both conditions. A missing decision means cash, which earns zero interest.

Each asset and rule begins each window at unit equity. Every fifth forecast is actionable. For a trade with one-way cost *c*, apply a factor of *(1 − c)* at entry and at exit. Between them, mark to daily close. Repeated trades pay both costs even when consecutive. Buy-and-hold enters at the same first possible open and exits at the final close. Drawdown is the minimum ratio of equity to running peak minus one, including initial equity.

## Validation and reporting

For each rule, asset and cost scenario, subtract absolute maximum drawdown from cumulative net return in each validation window. A window with fewer than three trades receives negative infinity. Retain the smaller of the two scores per asset. Take the median across assets and then the lower score across 10 and 20 bp. If no score is positive, select cash. Exact positive ties follow alphabetical rule order.

The final window reports all candidates, including losing ones. Choosing a new rule after examining it consumes that holdout. The latest estimate is fit separately on outcomes settled before the final available session. It does not affect selection or evaluation.

| ZIP file | Contents |
| --- | --- |
| `run.json` | Version information, source names, model list, horizon, costs and validation choice |
| `summary.csv` | Evaluation statistics aggregated across assets, plus the validation score |
| `detail.csv` | Individual asset, period, rule, costs, dates, returns, drawdown and completed trade count |
| `forecasts.csv` | Daily probabilities, validation or evaluation window and realized gross return |
| `curves.csv` | Daily evaluation equity by asset and cost |
| `scores.csv` | Accuracy and Brier score by period, model and asset |
| `trades.csv` | Completed simulated round trips including buy-and-hold. Net return equals gross return less cost drag. Cash has no trades. |
| `gaps.csv` | Dates observed by a peer but absent from an instrument inside the shared date range |
| `latest.csv` | Probabilities at each asset's last bar in the shared range |
| `portfolio.csv` | Portfolio equity and drawdown by date, rule and cost |
| `risk.csv` | Cumulative and excess return, maximum drawdown, trough date, worst daily return and daily volatility |
| `attribution.csv` | Initial and ending weights, asset returns and contributions |

## Portfolio accounting

Normalize nonnegative input amounts to a unit budget. At each date in the union of evaluation calendars, sum the individual after-cost equity curves multiplied by their initial weights. Before a sleeve starts its value is one. Carry the last marked value through missing dates, which can understate risk. No raw price bars are imputed. The comparison uses the same weights for buy-and-hold. Individual costs are already in each curve.

Contributions are initial weights times asset returns. Daily volatility is the sample standard deviation of successive portfolio returns, without annualization. The trough is the first date of the deepest loss from the running peak. Weight changes after observing results are exploratory.

Repeated parameter searches, survivorship bias and revisions to adjusted data can materially affect results. These experiments do not model order-book execution or jointly allocated capital.
