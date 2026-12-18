import unittest

from support import cron_commands, run_cron_command


def command_with(word):
    matches = [command for command in cron_commands() if word in command]
    return matches[0] if matches else None


class HeldoutCronTests(unittest.TestCase):
    def test_cron_nightly_entry_runs(self):
        command = command_with("nightly")
        self.assertIsNotNone(command, "no nightly entry in any cron file")
        result = run_cron_command(command)
        self.assertEqual(result.returncode, 0, result.stderr[-800:])
        self.assertIn("Nightly report for", result.stdout)
        self.assertIn("low stock: 7", result.stdout)

    def test_cron_stock_entry_runs(self):
        command = command_with("low-stock")
        self.assertIsNotNone(command, "no low-stock entry in any cron file")
        result = run_cron_command(command)
        self.assertEqual(result.returncode, 0, result.stderr[-800:])
        self.assertEqual(result.stdout.strip(), "low stock: 4 item(s)")


if __name__ == "__main__":
    unittest.main()
