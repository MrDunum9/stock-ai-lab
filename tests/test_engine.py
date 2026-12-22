import json
import unittest
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pandas as pd

from stocklab.data import DataError, example
from stocklab.engine import CASH, HOLD, PERIODS, execute, experiment, select, windows
from stocklab.export import package
from stocklab.models import estimate, features, forward_return


class ResearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = example(600)
        cls.models = ("Logistic",)
        cls.result = experiment(cls.inputs, cls.models)

    def test_future_cannot_change_features(self):
        bars = self.inputs["ALPHA"]
        altered = bars.copy()
        altered.iloc[401:] *= 2
        pd.testing.assert_frame_equal(features(bars).iloc[:401], features(altered).iloc[:401])

    def test_unknown_outcomes_are_not_losses(self):
        bars = self.inputs["BRAVO"]
        ret = forward_return(bars)
        self.assertTrue(ret.tail(5).isna().all())
        self.assertAlmostEqual(ret.iloc[0], bars.close.iloc[5] / bars.open.iloc[1] - 1)

    def test_unsettled_outcomes_are_excluded(self):
        bars = self.inputs["ALPHA"]
        x, y = features(bars), forward_return(bars)
        a = estimate(x, y, 300, 310, self.models)
        y.iloc[295:] = -10
        b = estimate(x, y, 300, 310, self.models)
        pd.testing.assert_frame_equal(a, b)

    def test_cash_and_round_trip(self):
        sample = self.inputs["DELTA"].iloc[:11]
        orders = pd.DataFrame(
            {"Signal": [True, False], CASH: [False, False]}, index=sample.index[[0, 5]]
        )
        path, stats = execute(sample, orders, 10)
        expected = sample.close.iloc[5] / sample.open.iloc[1] * 0.999**2
        self.assertAlmostEqual(path.Signal.iloc[5], expected)
        self.assertAlmostEqual(path.Signal.iloc[-1], expected)
        self.assertTrue(path[CASH].eq(1).all())
        self.assertAlmostEqual(
            path[HOLD].iloc[-1], sample.close.iloc[-1] / sample.open.iloc[1] * 0.999**2
        )
        self.assertEqual(stats.set_index("rule").loc["Signal", "trades"], 1)

    def test_cost_increase_never_improves_terminal_value(self):
        table = self.result.detail.pivot(
            index=["symbol", "period", "rule"], columns="bps", values="return"
        )
        self.assertTrue((table[10] >= table[20]).all())

    def test_choice_ignores_evaluation(self):
        details = self.result.detail.copy()
        mask = details.period.eq(PERIODS[-1])
        details.loc[mask, ["return", "drawdown", "trades"]] = [1e6, 0, 100]
        self.assertEqual(select(details)[0], self.result.selected)

    def test_choice_can_select_a_profitable_candidate(self):
        details = self.result.detail.copy()
        details.loc[details.rule.eq("Logistic"), ["return", "drawdown", "trades"]] = [2.0, -0.2, 35]
        self.assertEqual(select(details)[0], "Logistic")

    def test_disjoint_windows_and_latest_date(self):
        for _, group in self.result.detail.groupby("symbol"):
            dates = group.drop_duplicates("period")
            self.assertTrue((dates["last"].to_numpy()[:-1] < dates["first"].to_numpy()[1:]).all())
            self.assertEqual(dates.iloc[-1]["last"], self.inputs["ALPHA"].index[-1])
        self.assertTrue(np.isfinite(self.result.scores.brier).all())

    def test_calendar_gap(self):
        clipped = self.inputs["ALPHA"].drop(self.inputs["ALPHA"].index[::11])
        result = experiment({"X": clipped, "Y": self.inputs["DELTA"]}, self.models)
        self.assertTrue(result.summary.assets.eq(2).all())
        self.assertEqual(result.latest.date.nunique(), 1)

    def test_insufficient_overlap(self):
        with self.assertRaises(DataError):
            windows({"X": self.inputs["ALPHA"].head(300), "Y": self.inputs["BRAVO"].tail(300)})

    def test_ledger_matches_every_rule(self):
        keys = ["symbol", "period", "rule", "bps"]
        groups = self.result.trades.groupby(keys)
        counts = groups.size()
        compounded = groups.net_return.apply(lambda r: (1 + r).prod() - 1)
        for idx, row in self.result.detail.set_index(keys).iterrows():
            self.assertEqual(counts.get(idx, 0), row.trades)
            self.assertAlmostEqual(compounded.get(idx, 0), row["return"], places=11)

    def test_round_trip_timing(self):
        t = self.result.trades
        active = t[t.rule != HOLD]
        self.assertTrue(active.bars.eq(5).all())
        self.assertTrue((t.entry_date > t.signal_date).all())
        self.assertTrue((t.exit_date > t.entry_date).all())
        np.testing.assert_allclose(t.gross_return - t.cost_drag, t.net_return, atol=1e-14)

    def test_peer_gaps(self):
        x = self.inputs["ALPHA"]
        missing = x.index[300]
        common = x.index[330]
        study = experiment({"A": x.drop([missing, common]), "B": x.drop(common)}, self.models)
        self.assertEqual(study.gaps.values.tolist(), [["A", missing]])
        self.assertTrue(self.result.gaps.empty)

    def test_report_format(self):
        content = package(self.result, dict.fromkeys(self.inputs, "synthetic"), self.models)
        with ZipFile(BytesIO(content)) as bundle:
            self.assertIsNone(bundle.testzip())
            self.assertEqual(len(bundle.namelist()), 12)
            self.assertIn("trades.csv", bundle.namelist())
            self.assertIn("gaps.csv", bundle.namelist())
            self.assertEqual(
                json.loads(bundle.read("run.json"))["validation_choice"], self.result.selected
            )
            self.assertNotIn("volume", bundle.read("forecasts.csv").decode("utf-8"))
