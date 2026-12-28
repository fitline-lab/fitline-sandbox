"""Loan history and statistics: /history, /stats, the return day, and the history and stats commands."""

import io
import unittest

from shelf import cli, config, models, server


class HistoryTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.saved = (config.HISTORY_LIMIT, config.POPULAR_COUNT)
        self.book1 = models.add_book("Dune", "Herbert").id
        self.book2 = models.add_book("Emma", "Austen").id
        self.book3 = models.add_book("Ulysses", "Joyce").id
        self.ann = models.add_member("Ann").id
        self.ben = models.add_member("Ben").id

    def tearDown(self):
        config.HISTORY_LIMIT, config.POPULAR_COUNT = self.saved
        models.reset()

    def lend(self, book_id, member_id, on):
        status, data = server.dispatch(
            "POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})
        self.assertEqual(status, 201, data)

    def give_back(self, book_id, on=None):
        body = {"book_id": book_id}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)

    def test_return_on_day_is_recorded(self):
        self.lend(self.book1, self.ann, "2026-12-01")
        status, data = self.give_back(self.book1, "2026-12-05")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book1)
        status, rows = server.dispatch("GET", "/history", None)
        self.assertEqual(status, 200)
        self.assertEqual(rows[0]["lent"], "2026-12-01")
        self.assertEqual(rows[0]["returned"], "2026-12-05")

    def test_return_without_on_uses_today(self):
        import datetime
        self.lend(self.book1, self.ann, "2026-12-01")
        self.give_back(self.book1)
        _, rows = server.dispatch("GET", "/history", None)
        self.assertEqual(rows[0]["returned"], datetime.date.today().isoformat())

    def test_return_with_bad_on_is_400_and_book_stays_lent(self):
        self.lend(self.book1, self.ann, "2026-12-01")
        for bad in ("2026-13-01", "tomorrow", 20261201, "2026-1-1"):
            status, data = self.give_back(self.book1, bad)
            self.assertEqual(status, 400)
            self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertTrue(models.is_out(self.book1))
        _, rows = server.dispatch("GET", "/history", None)
        self.assertIsNone(rows[0]["returned"])

    def test_history_lists_latest_first_with_null_while_out(self):
        self.lend(self.book1, self.ann, "2026-12-01")
        self.lend(self.book2, self.ben, "2026-12-02")
        self.give_back(self.book1, "2026-12-03")
        status, rows = server.dispatch("GET", "/history", None)
        self.assertEqual(status, 200)
        self.assertEqual([(r["book_id"], r["member_id"]) for r in rows],
                         [(self.book2, self.ben), (self.book1, self.ann)])
        self.assertIsNone(rows[0]["returned"])
        self.assertEqual(rows[1]["returned"], "2026-12-03")

    def test_history_filters_by_member_and_book(self):
        self.lend(self.book1, self.ann, "2026-12-01")
        self.lend(self.book2, self.ben, "2026-12-02")
        self.lend(self.book3, self.ann, "2026-12-03")
        _, rows = server.dispatch("GET", "/history?member_id=%d" % self.ann, None)
        self.assertEqual([r["book_id"] for r in rows], [self.book3, self.book1])
        _, rows = server.dispatch("GET", "/history?book_id=%d" % self.ben, None)
        self.assertEqual([r["member_id"] for r in rows], [self.ben])
        _, rows = server.dispatch("GET", "/history?member_id=%d&book_id=%d" % (self.ann, self.book1), None)
        self.assertEqual([(r["book_id"], r["member_id"]) for r in rows], [(self.book1, self.ann)])

    def test_history_is_limited_to_history_limit_latest(self):
        config.HISTORY_LIMIT = 2
        self.lend(self.book1, self.ann, "2026-12-01")
        self.lend(self.book2, self.ben, "2026-12-02")
        self.lend(self.book3, self.ann, "2026-12-03")
        _, rows = server.dispatch("GET", "/history", None)
        self.assertEqual([r["book_id"] for r in rows], [self.book3, self.book2])

    def test_history_limit_default_is_50(self):
        self.assertEqual(config.HISTORY_LIMIT, 50)
        self.assertEqual(config.POPULAR_COUNT, 3)

    def test_history_is_empty_when_nothing_lent(self):
        status, rows = server.dispatch("GET", "/history", None)
        self.assertEqual((status, rows), (200, []))

    def test_stats_counts_and_popular(self):
        self.lend(self.book1, self.ann, "2026-12-01")
        self.give_back(self.book1, "2026-12-02")
        self.lend(self.book1, self.ben, "2026-12-03")
        self.lend(self.book2, self.ann, "2026-12-04")
        status, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(status, 200)
        self.assertEqual(data["books"], 3)
        self.assertEqual(data["members"], 2)
        self.assertEqual(data["loans"], 2)
        self.assertEqual(data["returns"], 1)
        self.assertEqual(data["popular"], [
            {"book_id": self.book1, "title": "Dune", "loans": 2},
            {"book_id": self.book2, "title": "Emma", "loans": 1},
        ])

    def test_popular_ties_by_book_id_and_limited(self):
        config.POPULAR_COUNT = 2
        for book in (self.book3, self.book1, self.book2):
            self.lend(book, self.ann, "2026-12-01")
            self.give_back(book, "2026-12-02")
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual([p["book_id"] for p in data["popular"]], [self.book1, self.book2])

    def test_popular_only_has_books_lent_at_least_once(self):
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(data["popular"], [])
        self.assertEqual(data["returns"], 0)

    def test_settings_are_read_when_used(self):
        config.POPULAR_COUNT = 1
        self.lend(self.book1, self.ann, "2026-12-01")
        self.lend(self.book2, self.ben, "2026-12-01")
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(len(data["popular"]), 1)


class HistoryCommandTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.saved = config.HISTORY_LIMIT
        self.book1 = models.add_book("Dune", "Herbert").id
        self.book2 = models.add_book("Emma", "Austen").id
        self.ann = models.add_member("Ann").id

    def tearDown(self):
        config.HISTORY_LIMIT = self.saved
        models.reset()

    def run_cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue().splitlines()

    def test_history_prints_latest_first_with_return_or_still_out(self):
        models.lend(self.book1, self.ann, models.parse_day("2026-12-01"))
        models.give_back(self.book1, models.parse_day("2026-12-04"))
        models.lend(self.book2, self.ann, models.parse_day("2026-12-05"))
        code, lines = self.run_cli("history", str(self.ann))
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("2026-12-05  book %d  still out" % self.book2), lines)
        self.assertTrue(lines[1].startswith("2026-12-01  book %d  returned 2026-12-04" % self.book1), lines)

    def test_history_with_no_loans_prints_nothing(self):
        code, lines = self.run_cli("history", str(self.ann))
        self.assertEqual((code, lines), (0, []))

    def test_history_unknown_member(self):
        code, lines = self.run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_history_without_member_is_usage(self):
        code, lines = self.run_cli("history")
        self.assertEqual(code, 2)
        self.assertTrue(lines[0].startswith("usage: history"))

    def test_history_command_is_in_help(self):
        out = io.StringIO()
        cli.main([], out)
        self.assertIn("history", out.getvalue())
        self.assertIn("stats", out.getvalue())

    def test_stats_prints_the_counts(self):
        models.lend(self.book1, self.ann, models.parse_day("2026-12-01"))
        models.give_back(self.book1, models.parse_day("2026-12-02"))
        models.lend(self.book2, self.ann, models.parse_day("2026-12-03"))
        code, lines = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("books 2  members 1  loans 1  returns 1"), lines)

    def test_stats_on_empty_library(self):
        models.reset()
        code, lines = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("books 0  members 0  loans 0  returns 0"), lines)


if __name__ == "__main__":
    unittest.main()
