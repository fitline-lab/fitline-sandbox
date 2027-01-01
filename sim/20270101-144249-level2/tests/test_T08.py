import io
import unittest

from shelf import cli, config, models, server


class TestLoanHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.other = server.dispatch("POST", "/books", {"title": "1984", "author": "Orwell"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]

    def lend(self, book_id, on):
        return server.dispatch("POST", "/loans", {
            "book_id": book_id, "member_id": self.member["id"], "on": on
        })

    def test_history_keeps_returned_loan_and_filters_latest_first(self):
        self.assertEqual(self.lend(self.book["id"], "2026-01-01")[0], 201)
        self.assertEqual(server.dispatch("POST", "/returns", {
            "book_id": self.book["id"], "on": "2026-01-03"
        })[0], 200)
        self.assertEqual(self.lend(self.book["id"], "2026-02-01")[0], 201)
        status, history = server.dispatch("GET", "/history?member_id=1")
        self.assertEqual(status, 200)
        self.assertEqual([h["lent"] for h in history], ["2026-02-01", "2026-01-01"])
        self.assertEqual(history[1]["returned"], "2026-01-03")

    def test_invalid_return_date_does_not_end_loan(self):
        self.lend(self.book["id"], "2026-01-01")
        result = server.dispatch("POST", "/returns", {"book_id": 1, "on": "tomorrow"})
        self.assertEqual(result, (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(server.dispatch("GET", "/loans")[1][0]["book_id"], 1)

    def test_stats_and_popular_use_all_loans(self):
        self.lend(self.book["id"], "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-01-02"})
        self.lend(self.book["id"], "2026-01-03")
        status, stats = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats["loans"], 1)
        self.assertEqual(stats["returns"], 1)
        self.assertEqual(stats["popular"][0]["loans"], 2)

    def test_cli_history_and_stats(self):
        self.lend(self.book["id"], "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-01-02"})
        out = io.StringIO()
        self.assertEqual(cli.main(["history", "1"], out), 0)
        self.assertIn("2026-01-01  book 1  returned 2026-01-02", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["stats"], out), 0)
        self.assertIn("books 2  members 1  loans 0  returns 1", out.getvalue())
