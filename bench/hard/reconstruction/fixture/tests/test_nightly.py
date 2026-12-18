import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, os.pardir, "scripts", "nightly_report.py")


def run_nightly(*args):
    return subprocess.run(
        [sys.executable, SCRIPT, *args],
        cwd=os.path.dirname(HERE),
        capture_output=True,
        text=True,
        timeout=60,
    )


class NightlyTests(unittest.TestCase):
    def test_nightly_all_dates(self):
        result = run_nightly("--date", "all")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("orders: 5", result.stdout)
        self.assertIn("revenue: USD 449.14", result.stdout)

    def test_nightly_single_day(self):
        result = run_nightly("--date", "2026-11-12")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("orders: 1", result.stdout)
        self.assertIn("low stock: 7", result.stdout)


if __name__ == "__main__":
    unittest.main()
