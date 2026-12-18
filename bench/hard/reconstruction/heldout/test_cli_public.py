import re
import unittest

from support import run_cli


def order_ids(stdout):
    return [int(m.group(1)) for m in re.finditer(r"^\s*(?:ORD-)?(\d{4})\b", stdout, re.MULTILINE)]


class HeldoutCliTests(unittest.TestCase):
    def test_help_lists_every_command(self):
        result = run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for command in ("list-orders", "invoice", "report", "low-stock", "customer"):
            self.assertIn(command, result.stdout)

    def test_list_orders_all(self):
        result = run_cli("list-orders")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(order_ids(result.stdout), list(range(1001, 1009)))

    def test_list_orders_paid(self):
        result = run_cli("list-orders", "--status", "paid")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(order_ids(result.stdout), [1001, 1003, 1007])

    def test_invoice_total(self):
        result = run_cli("invoice", "1002")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"TOTAL\s+USD 99\.74")
        self.assertRegex(result.stdout, r"Discount\s+USD 9\.49 \(10%\)")

    def test_invoice_bulk_discount(self):
        result = run_cli("invoice", "1007")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"Discount\s+USD 14\.84 \(15%\)")
        self.assertRegex(result.stdout, r"TOTAL\s+USD 97\.71")

    def test_invoice_unknown_order(self):
        result = run_cli("invoice", "9999")
        self.assertEqual(result.returncode, 2)
        self.assertIn("9999", result.stderr)

    def test_report_rounds_half_up(self):
        result = run_cli("report")
        self.assertEqual(result.returncode, 0, result.stderr)
        line = next((l for l in result.stdout.splitlines() if l.strip().startswith("cables")), "")
        self.assertEqual(line.split(), ["cables", "10.70", "4", "2.68"])

    def test_low_stock_default_threshold(self):
        result = run_cli("low-stock")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(re.findall(r"\b[A-Z]{3}-\d{2}\b", result.stdout), ["CAB-03", "ACC-02", "HDW-02", "CAB-01"])

    def test_customer_summary(self):
        result = run_cli("customer", "C001")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("orders: 2", result.stdout)
        self.assertIn("lifetime: USD 141.57", result.stdout)


if __name__ == "__main__":
    unittest.main()
