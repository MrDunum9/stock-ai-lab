import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from stocklab.__main__ import main
from stocklab.data import DataError, example, restrict_dates


class DateRangeTests(unittest.TestCase):
    def test_inclusive_and_open_bounds(self):
        data = example()
        for start, end in [
            (date(2025, 1, 1), None),
            (None, date(2025, 6, 30)),
            (date(2025, 1, 1), date(2025, 6, 30)),
        ]:
            frame = restrict_dates(data, start, end)["ALPHA"]
            if start:
                self.assertEqual(frame.index[0].date(), start)
            if end:
                self.assertEqual(frame.index[-1].date(), end)

    def test_empty_interval(self):
        with self.assertRaises(DataError):
            restrict_dates(example(), date(2030, 1, 1), None)

    def test_inverted_interval_stops_before_download(self):
        with (
            patch(
                "sys.argv",
                ["stocklab", "--symbols", "600036", "--start", "2026-01-01", "--end", "2025-01-01"],
            ),
            patch("stocklab.__main__.online") as fetch,
            redirect_stderr(StringIO()),
            self.assertRaises(SystemExit) as error,
        ):
            main()
        self.assertEqual(error.exception.code, 2)
        fetch.assert_not_called()

    def test_file_dates_reach_export(self):
        with TemporaryDirectory() as temp:
            source = Path(temp) / "example.csv"
            output = Path(temp) / "report.zip"
            example()["ALPHA"].to_csv(source)
            with (
                patch(
                    "sys.argv",
                    [
                        "stocklab",
                        "--files",
                        str(source),
                        "--end",
                        "2025-06-30",
                        "--models",
                        "Logistic",
                        "--out",
                        str(output),
                    ],
                ),
                redirect_stdout(StringIO()),
            ):
                main()
            with ZipFile(output) as z:
                meta = json.loads(z.read("run.json"))
                self.assertEqual(meta["evaluation_windows"]["Asset-01"]["last_exit"], "2025-06-30")
                self.assertNotIn(source.name, str(meta))
