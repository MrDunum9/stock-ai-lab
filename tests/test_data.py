import unittest
from datetime import date
from io import BytesIO
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

from stocklab.data import DataError, example, online, read_bars, read_file, symbols


class DataTests(unittest.TestCase):
    def setUp(self):
        self.frame = example(20)["ALPHA"].reset_index()

    def test_table_round_trip(self):
        expected = read_bars(self.frame)
        chinese = self.frame.rename(columns={"date": "日期", "close": "收盘"}).iloc[::-1]
        for format_name in [".csv", ".xlsx"]:
            with self.subTest(format_name):
                stream = BytesIO()
                if format_name == ".csv":
                    chinese.to_csv(stream, index=False)
                else:
                    chinese.to_excel(stream, index=False, engine="openpyxl")
                got = read_file(stream.getvalue(), format_name)
                pd.testing.assert_frame_equal(
                    got, expected, check_freq=False, check_index_type=False, check_dtype=False
                )

    def test_bad_cells(self):
        for field, bad in [
            ("volume", 0),
            ("low", 1e7),
            ("open", np.nan),
            ("close", np.inf),
            ("date", self.frame.date[1]),
        ]:
            with self.subTest(field), self.assertRaises(DataError):
                self.frame.copy().assign(
                    **{field: self.frame[field].mask(self.frame.index == 0, bad)}
                ).pipe(read_bars)

    def test_bad_files(self):
        for content, ext in [
            (b"", ".csv"),
            (b"abc", ".xlsx"),
            (b"abc", ".txt"),
            (b"x,y\n1,2", ".csv"),
        ]:
            with self.subTest(ext), self.assertRaises(DataError):
                read_file(content, ext)

    def test_symbol_list(self):
        self.assertEqual(symbols("000001， 600036\n000001;300750"), ["000001", "600036", "300750"])
        for bad in ["", "123", "AAPL", "000001;=1+2"]:
            with self.assertRaises(DataError):
                symbols(bad)

    def test_provider_fallback_and_date_filter(self):
        mock = Mock()
        mock.stock_zh_a_daily.side_effect = TimeoutError
        mock.stock_zh_a_hist.return_value = self.frame
        with patch.dict("sys.modules", {"akshare": mock}):
            result, label = online("600036", date(2025, 12, 20), date(2025, 12, 26))
        self.assertEqual(label, "Eastmoney")
        self.assertEqual(len(result), 5)
        self.assertEqual(mock.stock_zh_a_hist.call_args.kwargs["adjust"], "hfq")
