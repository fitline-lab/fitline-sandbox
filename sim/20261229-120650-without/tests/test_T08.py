import io
import unittest

from shelf import cli, config, models, server


class TestLoanHistoryAndStatistics(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_limit = config.HISTORY_LIMIT
        self.old_popular = config.POPULAR_COUNT

    def tearDown(self):
        config.HISTORY_LIMIT = self.old_limit
        config.POPULAR_COUNT = self.old_popular

    def add_book(self, title="Dune"):
        return server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})[1]

    def add_member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def lend(self, book_id, member_id, on=None):
        body = {"book_id": book_id, "member_id": member_id}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/loans", body)

    def give_back(self, book_id, on=None):
        body = {"book_id": book_id}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)

    def history(self, query=""):
        return server.dispatch("GET", "/history" + query)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_return_records_the_given_day(self):
        book = self.add_book()
        member = self.add_member()
        self.lend(book["id"], member["id"], on="2026-01-02")
        status, data = self.give_back(book["id"], on="2026-01-10")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(models.HISTORY[0].returned, "2026-01-10")
        status, rows = self.history()
        self.assertEqual(status, 200)
        self.assertEqual(rows[0]["lent"], "2026-01-02")
        self.assertEqual(rows[0]["returned"], "2026-01-10")

    def test_return_defaults_to_today(self):
        book = self.add_book()
        self.lend(book["id"], self.add_member()["id"])
        self.give_back(book["id"])
        self.assertEqual(self.history()[1][0]["returned"], models.today_text())

    def test_bad_return_day_keeps_the_book_lent(self):
        book = self.add_book()
        self.lend(book["id"], self.add_member()["id"])
        for bad in ("2026-13-01", "yesterday", 20260101, "2026-1-1"):
            status, data = self.give_back(book["id"], on=bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertIsNotNone(models.find_loan(book["id"]))
        self.assertIsNone(models.HISTORY[0].returned)

    def test_history_shows_books_still_out_as_null(self):
        book = self.add_book()
        self.lend(book["id"], self.add_member()["id"], on="2026-02-01")
        status, rows = self.history()
        self.assertEqual(status, 200)
        self.assertEqual(rows[0]["book_id"], book["id"])
        self.assertIsNone(rows[0]["returned"])

    def test_history_is_latest_first_and_filters(self):
        first, second = self.add_book("A"), self.add_book("B")
        ada, bob = self.add_member("Ada"), self.add_member("Bob")
        self.lend(first["id"], ada["id"], on="2026-01-01")
        self.give_back(first["id"], on="2026-01-05")
        self.lend(second["id"], bob["id"], on="2026-01-06")
        self.lend(first["id"], bob["id"], on="2026-01-07")
        _, rows = self.history()
        self.assertEqual([r["lent"] for r in rows], ["2026-01-07", "2026-01-06", "2026-01-01"])
        _, by_member = self.history("?member_id=%d" % bob["id"])
        self.assertEqual([r["book_id"] for r in by_member], [first["id"], second["id"]])
        _, by_book = self.history("?book_id=%d" % first["id"])
        self.assertEqual([r["member_id"] for r in by_book], [bob["id"], ada["id"]])
        _, both = self.history("?book_id=%d&member_id=%d" % (second["id"], ada["id"]))
        self.assertEqual(both, [])

    def test_history_keeps_at_most_the_limit_latest(self):
        config.HISTORY_LIMIT = 2
        book = self.add_book()
        member = self.add_member()
        for day in ("2026-01-01", "2026-01-02", "2026-01-03"):
            self.lend(book["id"], member["id"], on=day)
            self.give_back(book["id"], on=day)
        _, rows = self.history()
        self.assertEqual([r["lent"] for r in rows], ["2026-01-03", "2026-01-02"])

    def test_stats_counts_and_popular_books(self):
        config.POPULAR_COUNT = 2
        a, b, c = self.add_book("A"), self.add_book("B"), self.add_book("C")
        ada, bob = self.add_member("Ada"), self.add_member("Bob")
        self.add_member("Cy")
        self.lend(a["id"], ada["id"], on="2026-01-01")
        self.give_back(a["id"], on="2026-01-02")
        self.lend(b["id"], bob["id"], on="2026-01-03")
        self.give_back(b["id"], on="2026-01-04")
        self.lend(a["id"], bob["id"], on="2026-01-05")
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        # loans is the books out now (a is out again), returns the loans given back.
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]), (3, 3, 1, 2))
        self.assertEqual(data["popular"][0]["book_id"], a["id"])
        self.assertEqual(data["popular"][0]["title"], "A")
        self.assertEqual(data["popular"][0]["loans"], 2)
        self.assertEqual(data["popular"][1]["book_id"], b["id"])
        self.assertEqual(len(data["popular"]), 2)
        self.assertNotIn(c["id"], [p["book_id"] for p in data["popular"]])

    def test_popular_ties_go_by_book_id_and_limit_applies(self):
        config.POPULAR_COUNT = 2
        books = [self.add_book(str(i)) for i in range(4)]
        member = self.add_member()
        for book in reversed(books):
            self.lend(book["id"], member["id"], on="2026-01-01")
            self.give_back(book["id"], on="2026-01-02")
        _, data = server.dispatch("GET", "/stats")
        self.assertEqual([p["book_id"] for p in data["popular"]], [books[0]["id"], books[1]["id"]])

    def test_stats_on_empty_library(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]), (0, 0, 0, 0))
        self.assertEqual(data["popular"], [])

    def test_cli_history_prints_latest_first(self):
        book = self.add_book("Dune")
        other = self.add_book("Emma")
        member = self.add_member("Ada")
        self.lend(book["id"], member["id"], on="2026-01-01")
        self.give_back(book["id"], on="2026-01-09")
        self.lend(other["id"], member["id"], on="2026-01-10")
        code, text = self.run_cli("history", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(text.splitlines(), [
            "2026-01-10  book %d  still out" % other["id"],
            "2026-01-01  book %d  returned 2026-01-09" % book["id"],
        ])

    def test_cli_history_unknown_member(self):
        self.assertEqual(self.run_cli("history", "99"), (1, "no such member\n"))
        self.assertEqual(self.run_cli("history")[0], 1)

    def test_cli_stats_line(self):
        book = self.add_book()
        self.add_member()
        self.lend(book["id"], 1, on="2026-01-01")
        self.give_back(book["id"], on="2026-01-02")
        code, text = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 1  members 1  loans 0  returns 1", text.splitlines())

    def test_new_commands_have_help(self):
        code, text = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("history MEMBER_ID", text)
        self.assertIn("stats", text)


if __name__ == "__main__":
    unittest.main()
