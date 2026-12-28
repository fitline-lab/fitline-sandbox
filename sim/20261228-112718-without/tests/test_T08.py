import io
import unittest

from shelf import cli, models, server


class TestLoanHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        server.dispatch("POST", "/books", {"title": "One", "author": "A"})
        server.dispatch("POST", "/books", {"title": "Two", "author": "B"})
        server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, book, day):
        return server.dispatch("POST", "/loans", {"book_id": book, "member_id": 1, "on": day})

    def test_history_records_return_and_filters(self):
        self.lend(1, "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-01-03"})
        self.lend(2, "2026-01-04")
        status, history = server.dispatch("GET", "/history?member_id=1")
        self.assertEqual(status, 200)
        self.assertEqual(history[0]["returned"], None)
        self.assertEqual(history[1]["returned"], "2026-01-03")

    def test_return_rejects_invalid_date_without_ending_loan(self):
        self.lend(1, "2026-01-01")
        status, result = server.dispatch("POST", "/returns", {"book_id": 1, "on": "tomorrow"})
        self.assertEqual((status, result), (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(len(models.LOANS), 1)

    def test_stats_and_cli(self):
        self.lend(1, "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-01-02"})
        self.lend(2, "2026-01-03")
        self.assertEqual(server.dispatch("GET", "/stats")[1]["returns"], 1)
        output = io.StringIO()
        self.assertEqual(cli.main(["history", "1"], output), 0)
        self.assertIn("2026-01-03  book 2  still out", output.getvalue())
        output = io.StringIO()
        cli.main(["stats"], output)
        self.assertIn("books 2  members 1  loans 1  returns 1", output.getvalue())
