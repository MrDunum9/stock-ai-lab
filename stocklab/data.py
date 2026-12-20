"""Daily bars, deterministic examples, and optional network data sources."""

from __future__ import annotations

import re
from datetime import date, timedelta
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import numpy as np
import pandas as pd

FIELDS = ("open", "high", "low", "close", "volume")
ALIASES = dict(zip("日期 开盘 最高 最低 收盘 成交量".split(), ("date", *FIELDS), strict=True))
MAX_BYTES = 8 * 1024 * 1024


class DataError(ValueError):
    """A data issue safe to show without echoing the input file or provider response."""


def read_bars(source: pd.DataFrame) -> pd.DataFrame:
    """Validate a single series and return ascending, timezone-naive daily bars."""
    bars = source.rename(
        columns=lambda value: ALIASES.get(str(value).strip(), str(value).strip().lower())
    )
    required = ["date", *FIELDS]
    if bars.empty or not set(required) <= set(bars) or bars.columns.has_duplicates:
        raise DataError("需要唯一的 date、open、high、low、close、volume 列和有效数据。")
    try:
        days = pd.DatetimeIndex(pd.to_datetime(bars.date.astype(str), errors="raise"))
        if days.tz is not None:
            raise DataError("日期应为不含时区的交易日期。")
        numeric = bars.loc[:, list(FIELDS)].apply(pd.to_numeric).astype(float)
    except (ValueError, TypeError, OverflowError) as exc:
        raise DataError("无法解析日期或数值，请检查输入格式。") from exc
    numeric.index = days.normalize().rename("date")
    if numeric.index.hasnans or not numeric.index.is_unique:
        raise DataError("请移除空日期和重复交易日。")
    if not np.isfinite(numeric.to_numpy()).all() or (numeric <= 0).any().any():
        raise DataError("价格和成交量必须为有限正数，请检查缺失值或停牌记录。")
    if (numeric.high < numeric[["open", "close"]].max(axis=1)).any() or (
        numeric.low > numeric[["open", "close"]].min(axis=1)
    ).any():
        raise DataError("最高价或最低价与开收盘价不一致。")
    return numeric.sort_index()


def read_file(raw: bytes, extension: str) -> pd.DataFrame:
    if not 0 < len(raw) <= MAX_BYTES:
        raise DataError("每个文件大小应在 1 字节至 8 MiB 之间。")
    try:
        if extension.lower() == ".csv":
            frame = pd.read_csv(BytesIO(raw), encoding="utf-8-sig")
        elif extension.lower() == ".xlsx":
            with ZipFile(BytesIO(raw)) as archive:
                if sum(f.file_size for f in archive.infolist()) > MAX_BYTES * 8:
                    raise DataError("工作簿解压后超过 64 MiB。")
            frame = pd.read_excel(BytesIO(raw), engine="openpyxl")
        else:
            raise DataError("支持 UTF-8 CSV 或 XLSX。")
    except DataError:
        raise
    except (BadZipFile, ValueError, TypeError, OSError, KeyError, RuntimeError) as exc:
        raise DataError("无法读取表格，请检查格式、编码或文件完整性。") from exc
    return read_bars(frame)


def example(length: int = 900) -> dict[str, pd.DataFrame]:
    """Generate three correlated fictional assets with no external I/O."""
    rng = np.random.default_rng(7321)
    days = pd.bdate_range(end="2025-12-31", periods=length, name="date")
    market = rng.normal(0.00022, 0.009, length)
    series = {}
    for name, beta, sigma in [("ALPHA", 0.85, 0.008), ("BRAVO", 1.2, 0.012), ("DELTA", 0.6, 0.006)]:
        steps = beta * market + rng.normal(0.0001, sigma, length)
        close = 100 * np.exp(steps.cumsum())
        opening = np.r_[100, close[:-1]] * np.exp(rng.normal(0, 0.003, length))
        series[name] = pd.DataFrame(
            {
                "open": opening,
                "high": np.maximum(opening, close) * (1 + rng.uniform(0.001, 0.012, length)),
                "low": np.minimum(opening, close) * (1 - rng.uniform(0.001, 0.012, length)),
                "close": close,
                "volume": rng.lognormal(13, 0.45, length),
            },
            index=days,
        )
    return series


def symbols(text: str) -> list[str]:
    result = list(dict.fromkeys(v for v in re.split(r"[\s,，;；]+", text) if v))
    if not result or not all(re.fullmatch("[036][0-9]{5}", item) for item in result):
        raise DataError("请提供六位沪深 A 股代码，用逗号、空格或换行分隔。")
    return result


def online(code: str, start: date, end: date) -> tuple[pd.DataFrame, str]:
    """Return the actual data provider along with backward-adjusted bars."""
    if symbols(code) != [code] or start >= end:
        raise DataError("请检查股票代码及日期范围。")
    try:
        import akshare as ak
    except ImportError as exc:
        raise DataError("在线行情需要先安装 requirements-online.txt。") from exc
    params = dict(
        start_date=start.strftime("%Y%m%d"), end_date=end.strftime("%Y%m%d"), adjust="hfq"
    )
    exchange = "sh" if code.startswith("6") else "sz"
    sources = [
        ("Sina", lambda: ak.stock_zh_a_daily(symbol=exchange + code, **params)),
        ("Eastmoney", lambda: ak.stock_zh_a_hist(symbol=code, timeout=15, **params)),
    ]
    for provider, get in sources:
        try:
            bars = read_bars(get())
            bars = bars.loc[str(start) : str(end)]
            if not bars.empty:
                return bars, provider
        except Exception:
            # Upstream errors may include response data. Keep them out of the UI.
            continue
    raise DataError("两个行情源均未返回有效日线，请稍后重试或导入本地数据。")


def restrict_dates(
    frames: dict[str, pd.DataFrame], start: date | None, end: date | None
) -> dict[str, pd.DataFrame]:
    """Apply inclusive bounds before computing features or choosing common windows."""
    if start and end and start > end:
        raise DataError("起始日期不能晚于截止日期。")
    result = {}
    lower = pd.Timestamp(start) if start else None
    upper = pd.Timestamp(end) if end else None
    for key, frame in frames.items():
        selected = frame.loc[lower:upper]
        if selected.empty:
            raise DataError(f"{key} 在指定日期范围内没有行情。")
        result[key] = selected
    return result


def last_complete_date() -> date:
    return pd.Timestamp.now(tz="Asia/Shanghai").date() - timedelta(days=1)
