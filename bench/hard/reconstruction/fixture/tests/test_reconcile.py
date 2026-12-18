import contextlib
import io
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "tools"))

import reconcile  # noqa: E402


class ReconcileTests(unittest.TestCase):
    def test_reports_orphan_line(self):
        self.assertEqual(reconcile.reconcile("data"), ["line for unknown order 1099"])

    def test_main_exit_code(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = reconcile.main(["data"])
        self.assertEqual(code, 1)
        self.assertTrue(out.getvalue().endswith("1 problem(s)\n"))


if __name__ == "__main__":
    unittest.main()
