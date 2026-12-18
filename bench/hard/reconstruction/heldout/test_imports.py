import os
import sys
import unittest

from support import PACKAGE_PARENT, WORKDIR


class HeldoutImportTests(unittest.TestCase):
    def setUp(self):
        if PACKAGE_PARENT not in sys.path:
            sys.path.insert(0, PACKAGE_PARENT)
        os.chdir(WORKDIR)

    def test_build_invoice_import_path(self):
        from orderflow.invoice import build_invoice

        self.assertEqual(build_invoice(1001)["total"], 43.86)

    def test_round_money_import_path(self):
        from orderflow.pricing import round_money

        self.assertEqual((round_money(3.14159), round_money(10)), (3.14, 10.0))


if __name__ == "__main__":
    unittest.main()
