"""Signals estimated entirely from the information available at each close."""

from __future__ import annotations

from importlib.util import find_spec

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .data import DataError

HORIZON = 5
WARMUP = 19
DEFAULT_MODELS = ("Logistic", "Random Forest")
OPTIONAL = {"XGBoost": "xgboost", "Paddle": "paddle"}


def available() -> tuple[str, ...]:
    return DEFAULT_MODELS + tuple(key for key, module in OPTIONAL.items() if find_spec(module))


def features(bars: pd.DataFrame) -> pd.DataFrame:
    close = bars.close
    change = close.pct_change(fill_method=None)
    return pd.DataFrame(
        {
            "momentum_1": change,
            "momentum_5": close.pct_change(5, fill_method=None),
            "distance_5": close / close.rolling(5).mean() - 1,
            "distance_20": close / close.rolling(20).mean() - 1,
            "volatility_10": change.rolling(10).std(),
            "volume_change": bars.volume.pct_change(fill_method=None),
            "range": (bars.high - bars.low) / close,
        }
    )


def forward_return(bars: pd.DataFrame) -> pd.Series:
    """Gross outcome from next open to fifth close. Missing tail stays unknown."""
    return bars.close.shift(-HORIZON) / bars.open.shift(-1) - 1


def _paddle(train: np.ndarray, target: np.ndarray, test: np.ndarray) -> np.ndarray:
    import paddle

    paddle.seed(42)
    net = paddle.nn.Sequential(
        paddle.nn.Linear(train.shape[1], 16), paddle.nn.ReLU(), paddle.nn.Linear(16, 2)
    )
    optimizer = paddle.optimizer.Adam(learning_rate=0.01, parameters=net.parameters())
    x = paddle.to_tensor(train, dtype="float32")
    y = paddle.to_tensor(target, dtype="int64")
    for _ in range(50):
        optimizer.clear_grad()
        loss = paddle.nn.functional.cross_entropy(net(x), y)
        loss.backward()
        optimizer.step()
    net.eval()
    with paddle.no_grad():
        logits = net(paddle.to_tensor(test, dtype="float32"))
        return paddle.nn.functional.softmax(logits, axis=1).numpy()[:, 1]


def predict(name: str, train: np.ndarray, target: np.ndarray, test: np.ndarray) -> np.ndarray:
    if name == "Paddle":
        return _paddle(train, target, test)
    if name == "Logistic":
        estimator = LogisticRegression(max_iter=500)
    elif name == "Random Forest":
        estimator = RandomForestClassifier(n_estimators=100, min_samples_leaf=8, random_state=42)
    elif name == "XGBoost":
        from xgboost import XGBClassifier

        estimator = XGBClassifier(
            n_estimators=80, max_depth=3, learning_rate=0.05, random_state=42, n_jobs=2
        )
    else:
        raise DataError("未知模型。")
    estimator.fit(train, target)
    return estimator.predict_proba(test)[:, 1]


def estimate(
    matrix: pd.DataFrame, returns: pd.Series, start: int, stop: int, models: tuple[str, ...]
) -> pd.DataFrame:
    """Train on outcomes settled strictly before the first prediction date."""
    train_end = start - HORIZON
    history = matrix.iloc[WARMUP:train_end]
    outcomes = returns.iloc[WARMUP:train_end]
    if len(history) < 80 or outcomes.isna().any():
        raise DataError("可训练的完整样本不足，请扩展历史区间。")
    y = (outcomes > 0).to_numpy(dtype=int)
    if np.unique(y).size < 2:
        raise DataError("训练段内只有一种涨跌标签。")
    future = matrix.iloc[start:stop]
    scaler = StandardScaler().fit(history)
    x_train, x_test = scaler.transform(history), scaler.transform(future)
    output = pd.DataFrame(index=future.index)
    output["Base rate"] = float(y.mean())
    for name in models:
        output[name] = predict(name, x_train, y, x_test)
    if not np.isfinite(output.to_numpy()).all():
        raise DataError("模型输出包含无效数值。")
    return output
