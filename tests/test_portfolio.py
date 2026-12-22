import unittest

import numpy as np
import pandas as pd

from stocklab.data import DataError
from stocklab.engine import HOLD
from stocklab.portfolio import allocation, combine


class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.curves = pd.DataFrame(
            {
                "date": pd.to_datetime(
                    [
                        "2025-01-01",
                        "2025-01-02",
                        "2025-01-04",
                        "2025-01-02",
                        "2025-01-03",
                        "2025-01-04",
                    ]
                ),
                "symbol": ["Z"] * 3 + ["A"] * 3,
                "bps": 10,
                "Rule": [1, 1.2, 0.8, 1, 1.4, 1.2],
                HOLD: [1, 1.1, 1.1, 1, 1.1, 1.1],
            }
        )

    def test_weight_validation(self):
        for bad in [[0, 0], [1], [-1, 2], [float("nan"), 2], [1, np.inf]]:
            with self.assertRaises(DataError):
                allocation(["Z", "A"], bad)

    def test_missing_dates_and_input_order(self):
        result = combine(self.curves, [3, 1])
        path = result.history.query("rule=='Rule'")
        np.testing.assert_allclose(path.equity, [1, 1.15, 1.25, 0.9])
        self.assertAlmostEqual(path.drawdown.min(), -0.28)
        self.assertAlmostEqual(result.risk.iloc[0].excess, -0.2)

    def test_attribution(self):
        result = combine(self.curves, [3, 1])
        for row in result.risk.itertuples():
            parts = result.attribution[result.attribution.rule == row.rule]
            self.assertAlmostEqual(parts.ending_weight.sum(), 1)
            self.assertAlmostEqual(parts.contribution.sum(), row.total_return)

    def test_equal_and_zero_weight(self):
        self.assertAlmostEqual(combine(self.curves).risk.iloc[0].total_return, 0)
        self.assertAlmostEqual(combine(self.curves, [0, 1]).risk.iloc[0].total_return, 0.2)
