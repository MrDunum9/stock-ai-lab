"""Combine independently funded evaluation sleeves without daily rebalancing."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import DataError
from .engine import HOLD


@dataclass
class Portfolio:
    weights: pd.Series
    history: pd.DataFrame
    risk: pd.DataFrame
    attribution: pd.DataFrame


def allocation(symbols, amounts=None):
    symbols = list(symbols)
    values = np.ones(len(symbols)) if amounts is None else np.asarray(amounts, dtype=float)
    if not symbols or values.shape != (len(symbols),):
        raise DataError("请按输入顺序为每个标的指定一个权重。")
    if not np.isfinite(values).all() or (values < 0).any() or not values.max() > 0:
        raise DataError("权重应为非负有限数，且至少一项大于零。")
    scaled = values / values.max()
    return pd.Series(scaled / scaled.sum(), index=symbols, name="weight")


def combine(curves, amounts=None):
    weights = allocation(curves.symbol.unique(), amounts)
    paths, stats, records = [], [], []
    rules = curves.columns.drop(["date", "symbol", "bps"])
    for cost, group in curves.groupby("bps", sort=True):
        for rule in rules:
            values = group.pivot(index="date", columns="symbol", values=rule).sort_index()
            values = values.loc[:, weights.index]
            # Unstarted sleeves sit in cash. During gaps, carry only the last marked NAV.
            marked = values.ffill().fillna(1.0)
            equity = marked.mul(weights, axis=1).sum(axis=1)
            drawdown = equity / equity.cummax() - 1
            daily = equity.pct_change(fill_method=None)
            paths.append(
                pd.DataFrame(
                    {
                        "date": equity.index,
                        "rule": rule,
                        "bps": cost,
                        "equity": equity.to_numpy(),
                        "drawdown": drawdown.to_numpy(),
                    }
                )
            )
            stats.append(
                {
                    "rule": rule,
                    "bps": cost,
                    "total_return": equity.iloc[-1] - 1,
                    "max_drawdown": drawdown.min(),
                    "worst_day": daily.min(),
                    "daily_volatility": daily.std(),
                    "trough_date": drawdown.idxmin() if drawdown.min() < 0 else pd.NaT,
                }
            )
            end = marked.iloc[-1]
            records.append(
                pd.DataFrame(
                    {
                        "symbol": weights.index,
                        "rule": rule,
                        "bps": cost,
                        "weight": weights.values,
                        "asset_return": end.values - 1,
                        "contribution": weights.values * (end.values - 1),
                        "ending_weight": weights.values * end.values / equity.iloc[-1],
                    }
                )
            )
    risk = pd.DataFrame(stats)
    bench = risk[risk.rule == HOLD].set_index("bps").total_return
    risk["excess"] = risk.total_return - risk.bps.map(bench)
    return Portfolio(
        weights, pd.concat(paths, ignore_index=True), risk, pd.concat(records, ignore_index=True)
    )
