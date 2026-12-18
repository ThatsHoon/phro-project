import os
import unittest
from unittest import mock

from orderflow import settings


class SettingsTests(unittest.TestCase):
    def tearDown(self):
        settings.reset()

    def test_ini_currency(self):
        settings.reset()
        self.assertEqual(settings.get("currency"), "USD")

    def test_env_override(self):
        with mock.patch.dict(os.environ, {"ORDERFLOW_LOW_STOCK_THRESHOLD": "7"}):
            settings.reset()
            self.assertEqual(settings.get_int("low_stock_threshold"), 7)


if __name__ == "__main__":
    unittest.main()
