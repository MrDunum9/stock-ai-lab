import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest


class DashboardTests(unittest.TestCase):
    def test_operate_offline(self):
        app = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=90
        )
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(len(app.tabs), 5)
        self.assertEqual(app.metric[0].value, "3")
        app.text_input[0].set_value("0 0 0").run()
        self.assertTrue(app.error)
        self.assertFalse(app.exception)
        app.text_input[0].set_value("5 3 2").run()
        self.assertFalse(app.error)
        self.assertFalse(app.exception)
        app.sidebar.radio[0].set_value("本地文件").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.metric), 0)
        app.sidebar.radio[0].set_value("合成示例").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.tabs), 5)
