import io
import unittest

from shelf import cli, models, server


class TestHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def test_history_return_and_stats(self):
        ids = {"book_id": self.book["id"], "member_id": self.member["id"]}
        server.dispatch("POST", "/loans", dict(ids, on="2026-01-02"))
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-01-03"})[0], 200)
        status, history = server.dispatch("GET", "/history")
        self.assertEqual((status, history[0]["returned"]), (200, "2026-01-03"))
        self.assertEqual(server.dispatch("GET", "/stats")[1]["returns"], 1)

    def test_bad_return_date_does_not_end_loan(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 1})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": 1, "on": "no"})[0], 400)
        self.assertEqual(len(models.LOANS), 1)

    def test_history_command(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 1})
        out = io.StringIO()
        self.assertEqual(cli.main(["history", "1"], out), 0)
        self.assertIn("still out", out.getvalue())
