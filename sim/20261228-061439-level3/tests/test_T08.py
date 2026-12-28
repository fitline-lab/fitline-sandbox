import io
import unittest

from shelf import cli, config, models, server


class TestLoanHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.other = server.dispatch(
            "POST", "/books", {"title": "Emma", "author": "Austen"})[1]
        self.member = server.dispatch(
            "POST", "/members", {"name": "Ada"})[1]

    def lend(self, book, on):
        return server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": self.member["id"], "on": on,
        })

    def test_return_date_and_history(self):
        self.lend(self.book, "2026-01-01")
        status, data = server.dispatch(
            "POST", "/returns", {"book_id": self.book["id"], "on": "2026-01-05"})
        self.assertEqual(status, 200)
        self.assertEqual(data["lent"], "2026-01-01")
        self.assertEqual(server.dispatch("GET", "/history")[1][0]["returned"],
                         "2026-01-05")

    def test_bad_return_date_does_not_return_book(self):
        self.lend(self.book, "2026-01-01")
        self.assertEqual(
            server.dispatch("POST", "/returns",
                            {"book_id": self.book["id"], "on": "not a date"}),
            (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(len(models.LOANS), 1)

    def test_stats_and_cli(self):
        self.lend(self.book, "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": self.book["id"],
                                             "on": "2026-01-02"})
        self.lend(self.other, "2026-01-03")
        stats = server.dispatch("GET", "/stats")[1]
        self.assertEqual((stats["books"], stats["members"], stats["loans"],
                          stats["returns"]), (2, 1, 1, 1))
        self.assertEqual(stats["popular"][0]["book_id"], self.book["id"])
        out = io.StringIO()
        self.assertEqual(cli.main(["history", str(self.member["id"])], out), 0)
        self.assertIn("2026-01-03  book 2  still out", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["stats"], out), 0)
        self.assertEqual(out.getvalue().strip(), "books 2  members 1  loans 1  returns 1")


if __name__ == "__main__":
    unittest.main()
