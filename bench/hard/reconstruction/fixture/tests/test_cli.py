import unittest

from tests.helpers import run_cli


class CliTests(unittest.TestCase):
    def test_cli_list_orders_by_status(self):
        result = run_cli("list-orders", "--status", "shipped")
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = result.stdout.strip().splitlines()[1:]
        self.assertEqual([row.split()[0] for row in rows], ["1002", "1006"])

    def test_cli_invoice_total(self):
        result = run_cli("invoice", "1003")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TOTAL     USD 128.25", result.stdout)

    def test_cli_unknown_order_exit_code(self):
        result = run_cli("invoice", "9999")
        self.assertEqual(result.returncode, 2)
        self.assertIn("order 9999 not found", result.stderr)

    def test_cli_low_stock_quiet(self):
        result = run_cli("low-stock", "--quiet")
        self.assertEqual(result.stdout.strip(), "low stock: 4 item(s)")

    def test_cli_report_total(self):
        result = run_cli("report")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("TOTAL USD 449.14", result.stdout)


if __name__ == "__main__":
    unittest.main()
