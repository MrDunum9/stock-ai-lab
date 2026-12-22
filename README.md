# Stock AI Lab

[![Checks](https://github.com/MrDunum9/stock-ai-lab/actions/workflows/check.yml/badge.svg)](https://github.com/MrDunum9/stock-ai-lab/actions/workflows/check.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-087967)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-326391)](requirements.txt)

**[中文使用指南](docs/guide.zh-CN.md)** · [Research design](docs/method.md) · [Contributing](CONTRIBUTING.md)

Compare five-session forecasts against cash and buy-and-hold across multiple equities. Train on expanding windows, choose a rule on two validation periods, then inspect its performance on a separate period at two transaction costs.

The dashboard is in Simplified Chinese. The command line prints English tables. The default run generates three fictional price series locally and requires no data subscription or API key.

![Dashboard showing a synthetic three-asset study with normalized prices and the effect of two transaction costs](docs/overview.png)

## Run the example

Use Python 3.12 or 3.13. From the repository root, create and activate a virtual environment, then install the base dependencies. On Windows, double-click `start.cmd` to do this and launch the dashboard.

```sh
git clone https://github.com/MrDunum9/stock-ai-lab.git
cd stock-ai-lab
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell alternative
# .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

For a headless experiment, run `python -m stocklab --out demo.zip`. The command refuses to overwrite an existing report. Open `run.json` for the selected rule and dependency versions, then compare `summary.csv` and the individual rows in `detail.csv`. A cash selection means no candidate cleared the validation threshold.

### Portfolio comparison

Open **组合分析** to compare the evaluation equity and drawdown against a buy-and-hold portfolio with the same initial weights. Leave weights empty for equal funding or enter relative amounts in input order. For the three synthetic series, try:

```sh
python -m stocklab --weights 5 3 2 --out weighted.zip
```

The weights apply only to evaluation. Each asset keeps its own gains or losses. No capital is transferred between assets. The unweighted overview and validation ranking remain unchanged. See [portfolio assumptions](docs/method.md#portfolio-accounting) before comparing results.

### Audit a run

Open **单标的回测** to review entry and exit dates, costs and net returns for each simulated trade. The ZIP includes all periods, assets, rules and both costs in `trades.csv`. Filter to a single asset, period, rule and cost before compounding returns. `gaps.csv` flags dates seen in another instrument but missing from this one within the common range. No prices are imputed.

## Bring your own daily bars

Use one UTF-8 CSV or XLSX workbook per instrument. The first worksheet must contain these fields. Extra columns are ignored.

| Field | Input |
| --- | --- |
| `date` | One date per session, preferably YYYY-MM-DD |
| `open`, `high`, `low`, `close` | Positive prices on a consistent adjustment basis |
| `volume` | Positive volume in consistent units |

Supply at least 250 overlapping sessions, preferably several years. Each file is limited to 8 MiB. Files are numbered by input order. The report excludes input paths and raw bars but contains dated model outputs and realized returns.

```sh
python -m stocklab --files asset-a.csv asset-b.xlsx --out comparison.zip
```

Use `--start YYYY-MM-DD` and `--end YYYY-MM-DD` to filter the demo, files or downloaded bars before training. Both bounds are inclusive. Local inputs default to all rows. The CLI prints each asset's evaluation window. Check `evaluation_windows` in `run.json` for the first signal and last exit after alignment.

### Optional data and models

| Capability | Install |
| --- | --- |
| Shanghai and Shenzhen A-share history via AKShare | `python -m pip install -r requirements-online.txt` |
| XGBoost and a PaddlePaddle neural network on supported platforms | `python -m pip install -r requirements-models.txt` |

```sh
python -m stocklab --symbols 000001,600036 --start 2016-01-01
python -m stocklab --models Logistic "Random Forest" XGBoost Paddle
```

The base installation includes logistic regression, random forest, a 120-session moving average, an equal-weight probability blend and a trend-filtered blend. Online mode sends symbols and dates to external providers. It excludes the current Shanghai calendar day by default. Inspect the returned dates for stale quotes and keep permitted input snapshots for reproducibility.

## Interpreting the results

- **Forecasts** estimate whether the fifth close exceeds the next open. Brier scores measure probability error. Lower is better.
- **Execution** uses non-overlapping five-session positions. Both entry and exit incur 10 or 20 basis points in separate scenarios.
- **Selection** penalizes drawdowns and checks the weaker validation window. The evaluation window is excluded from ranking.
- **Aggregation** reports the mean of individual asset returns and the worst individual drawdown. The separate portfolio view tracks fixed initial allocations over time.

Historical simulations omit liquidity limits, suspensions, price limits, taxes beyond assumed costs and additional slippage. Results depend on universe selection, data revisions and entry timing. This is research software, not investment advice. There is no broker connection or order execution.

## License

[MIT](LICENSE) covers the project code. Third-party data remains subject to its providers’ terms. No market history is bundled.
