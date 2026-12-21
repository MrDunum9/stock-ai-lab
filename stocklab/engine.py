"""Walk-forward validation, execution and cost-sensitive selection."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import DataError
from .models import DEFAULT_MODELS, HORIZON, estimate, features, forward_return

COSTS = (10, 20)
HOLD = "Buy & hold"
CASH = "Cash"
PERIODS = ("Validation A", "Validation B", "Evaluation")


@dataclass
class Report:
    selected: str
    summary: pd.DataFrame
    detail: pd.DataFrame
    forecasts: pd.DataFrame
    latest: pd.DataFrame
    curves: pd.DataFrame
    scores: pd.DataFrame
    trades: pd.DataFrame
    gaps: pd.DataFrame

    @property
    def coverage(self) -> pd.DataFrame:
        """Actual first signal and final exit for each asset, after calendar alignment."""
        final = self.detail.loc[self.detail.period.eq(PERIODS[-1]), ["symbol", "first", "last"]]
        return final.drop_duplicates().reset_index(drop=True)


def windows(universe: dict[str, pd.DataFrame]) -> tuple[pd.Timestamp, ...]:
    if not universe or any(frame.empty for frame in universe.values()):
        raise DataError("请输入至少一个非空标的。")
    start = max(frame.index.min() for frame in universe.values())
    end = min(frame.index.max() for frame in universe.values())
    calendar = sorted({d for frame in universe.values() for d in frame.index if start <= d <= end})
    if len(calendar) < 250:
        raise DataError("共同日期区间至少需要 250 个交易日，建议使用三年以上的日线。")
    return tuple(calendar[len(calendar) * k // 6] for k in (0, 3, 4, 5)) + (end,)


def execute(
    prices: pd.DataFrame, orders: pd.DataFrame, bps: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One unit of capital per rule. Each order owns five full daily bars."""
    if len(orders) == 0 or len(prices) != len(orders) * HORIZON + 1:
        raise ValueError("Inconsistent orders and execution window.")
    if not orders.index.equals(prices.index[:-1:HORIZON]):
        raise ValueError("Signal dates must match the execution grid.")
    cost = 1 - bps / 10_000
    days = prices.iloc[1:]
    opens, closes = (days[k].to_numpy() for k in ("open", "close"))
    factors = closes / np.roll(closes, 1)
    factors[::HORIZON] = closes[::HORIZON] / opens[::HORIZON] * cost
    factors[HORIZON - 1 :: HORIZON] *= cost
    invested = np.repeat(orders.to_numpy(dtype=bool), HORIZON, axis=0)
    growth = np.where(invested, factors[:, None], 1.0)
    matrix = np.vstack([np.ones(len(orders.columns)), growth.cumprod(axis=0)])
    path = pd.DataFrame(matrix, index=prices.index, columns=orders.columns)
    path[HOLD] = np.r_[1.0, closes / opens[0] * cost]
    path.loc[path.index[-1], HOLD] *= cost
    total = path.iloc[-1] - 1
    counts = orders.sum().astype(int)
    counts[HOLD] = 1
    metrics = (
        pd.DataFrame(
            {
                "return": total,
                "excess": total - total[HOLD],
                "drawdown": (path / path.cummax() - 1).min(),
                "trades": counts,
            }
        )
        .rename_axis("rule")
        .reset_index()
    )
    return path, metrics


def ledger(prices: pd.DataFrame, orders: pd.DataFrame, bps: int) -> pd.DataFrame:
    """Reconstruct round trips directly from the execution grid, including passive holding."""
    slot, column = np.nonzero(orders.to_numpy(dtype=bool))
    signal = np.r_[slot * HORIZON, 0]
    entry = signal + 1
    exit_row = np.r_[slot * HORIZON + HORIZON, len(prices) - 1]
    factor = prices.close.to_numpy()[exit_row] / prices.open.to_numpy()[entry]
    net = factor * (1 - bps / 10000) ** 2
    return pd.DataFrame(
        {
            "rule": [*orders.columns[column], HOLD],
            "signal_date": prices.index[signal],
            "entry_date": prices.index[entry],
            "exit_date": prices.index[exit_row],
            "bars": exit_row - signal,
            "gross_return": factor - 1,
            "cost_drag": factor - net,
            "net_return": net - 1,
            "bps": bps,
        }
    )


def calendar_gaps(universe, bounds):
    """Only flag dates actually observed for a peer inside the shared range."""
    calendars = {s: f.loc[bounds[0] : bounds[-1]].index for s, f in universe.items()}
    union = pd.DatetimeIndex(sorted(set().union(*calendars.values())))
    return pd.DataFrame(
        [(s, d) for s, index in calendars.items() for d in union.difference(index)],
        columns=["symbol", "date"],
    )


def select(detail: pd.DataFrame) -> tuple[str, pd.Series]:
    """No evaluation returns, trade counts or drawdowns enter this ranking."""
    eligible = detail[(detail.period != PERIODS[-1]) & ~detail.rule.isin([HOLD, CASH])].copy()
    eligible["utility"] = eligible["return"] + eligible.drawdown
    eligible.loc[eligible.trades < 3, "utility"] = -np.inf
    weakest = eligible.groupby(["rule", "bps", "symbol"]).utility.min()
    median = weakest.groupby(["rule", "bps"]).median()
    robust = median.groupby("rule").min()
    best = str(robust.idxmax()) if robust.max() > 0 else CASH
    return best, robust.replace(-np.inf, np.nan)


def experiment(
    universe: dict[str, pd.DataFrame], models: tuple[str, ...] = DEFAULT_MODELS
) -> Report:
    if not models or len(set(models)) != len(models):
        raise DataError("请至少选择一种模型，且不要重复。")
    bounds = windows(universe)
    trades = []
    logs, estimates, scores, curves, snapshots = [], [], [], [], []
    for symbol, raw in universe.items():
        bars = raw.loc[bounds[0] : bounds[-1]]
        matrix, outcome = features(bars), forward_return(bars)
        trend = bars.close > bars.close.rolling(120).mean()
        cuts = list(bars.index.searchsorted(bounds[1:4])) + [len(bars)]
        if cuts[0] < 120 or min(np.diff(cuts)) < 31:
            raise DataError(f"{symbol} 的分段数据不足，请延长日期范围或检查缺失日期。")
        for period, left, right in zip(PERIODS, cuts[:-1], cuts[1:], strict=True):
            # Align from the end so the final exit is on the last available bar.
            first = left + (right - left - 1) % HORIZON
            prob = estimate(matrix, outcome, first, right - HORIZON, models)
            actual = outcome.loc[prob.index]
            for key in prob.columns:
                error = prob[key] - actual.gt(0).astype(float)
                scores.append(
                    dict(
                        symbol=symbol,
                        period=period,
                        model=key,
                        accuracy=(prob[key].ge(0.5) == actual.gt(0)).mean(),
                        brier=(error**2).mean(),
                        samples=len(actual),
                    )
                )
            estimates.append(
                prob.assign(symbol=symbol, period=period, gross_return=actual).reset_index()
            )
            signals = prob.loc[:, list(models)].ge(0.5)
            signals["MA120"] = trend.loc[prob.index]
            signals["Blend"] = prob.loc[:, list(models)].mean(axis=1).ge(0.5)
            signals["Blend + MA120"] = signals["Blend"] & signals["MA120"]
            signals[CASH] = False
            orders = signals.iloc[::HORIZON]
            block = bars.iloc[first:right]
            for cost in COSTS:
                path, stats = execute(block, orders, cost)
                trades.append(ledger(block, orders, cost).assign(symbol=symbol, period=period))
                logs.append(
                    stats.assign(
                        symbol=symbol,
                        bps=cost,
                        period=period,
                        first=block.index[0],
                        last=block.index[-1],
                    )
                )
                if period == PERIODS[-1]:
                    curves.append(path.assign(symbol=symbol, bps=cost).reset_index())
        latest = estimate(matrix, outcome, len(bars) - 1, len(bars), models)
        snapshots.append(latest.assign(symbol=symbol).reset_index())
    detail = pd.concat(logs, ignore_index=True)
    winner, ranking = select(detail)
    final = detail[detail.period == PERIODS[-1]]
    summary = (
        final.groupby(["rule", "bps"], sort=False)
        .agg(
            assets=("symbol", "size"),
            mean_return=("return", "mean"),
            median_excess=("excess", "median"),
            worst_drawdown=("drawdown", "min"),
            beat_hold=("excess", lambda v: v.gt(0).mean()),
        )
        .reset_index()
    )
    summary["score"] = summary.rule.map(ranking)
    summary.loc[summary.rule == CASH, "score"] = 0.0
    return Report(
        winner,
        summary,
        detail,
        pd.concat(estimates, ignore_index=True),
        pd.concat(snapshots, ignore_index=True),
        pd.concat(curves, ignore_index=True),
        pd.DataFrame(scores),
        pd.concat(trades, ignore_index=True),
        calendar_gaps(universe, bounds),
    )
