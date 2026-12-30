"""Loan history and statistics."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class HistorySetUp(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, self.bob = server.dispatch("POST", "/members", {"name": "Bob"})

    def lend(self, book, member, on):
        return server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": on}
        )

    def give_back(self, book, on=None):
        body = {"book_id": book["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)


class TestReturnDay(HistorySetUp):
    def test_return_takes_the_day_given(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        status, _ = self.give_back(self.dune, on="2026-03-05")
        self.assertEqual(status, 200)
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], "2026-03-05")

    def test_return_is_today_by_default(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune)
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], models.today().isoformat())

    def test_a_return_day_that_is_not_a_date_is_refused_and_the_book_stays_out(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        status, data = self.give_back(self.dune, on="next tuesday")
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertIsNotNone(models.find_loan(self.dune["id"]))


class TestHistoryRoute(HistorySetUp):
    def test_latest_loan_comes_first_and_out_books_have_null_returned(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.lend(self.emma, self.bob, "2026-03-02")
        self.give_back(self.dune, on="2026-03-04")
        status, history = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["book_id"], self.emma["id"])
        self.assertEqual(history[0]["member_id"], self.bob["id"])
        self.assertEqual(history[0]["lent"], "2026-03-02")
        self.assertIsNone(history[0]["returned"])
        self.assertEqual(history[1]["returned"], "2026-03-04")

    def test_history_keeps_loans_after_they_are_returned(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        self.assertIsNone(models.find_loan(self.dune["id"]))
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(len(history), 1)

    def test_filter_by_member(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.lend(self.emma, self.bob, "2026-03-02")
        _, history = server.dispatch("GET", "/history?member_id=%d" % self.ada["id"])
        self.assertEqual([h["book_id"] for h in history], [self.dune["id"]])

    def test_filter_by_book(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        self.lend(self.dune, self.bob, "2026-03-03")
        _, history = server.dispatch("GET", "/history?book_id=%d" % self.dune["id"])
        self.assertEqual([h["member_id"] for h in history], [self.bob["id"], self.ada["id"]])

    def test_at_most_history_limit_entries_the_latest(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        self.lend(self.emma, self.ada, "2026-03-03")
        self.give_back(self.emma, on="2026-03-04")
        self.lend(self.dune, self.bob, "2026-03-05")
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, history = server.dispatch("GET", "/history")
        self.assertEqual([h["lent"] for h in history], ["2026-03-05", "2026-03-03"])


class TestStatsRoute(HistorySetUp):
    def test_counts_books_members_loans_and_returns(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        self.lend(self.emma, self.bob, "2026-03-03")
        status, stats = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats["books"], 2)
        self.assertEqual(stats["members"], 2)
        self.assertEqual(stats["loans"], 1)
        self.assertEqual(stats["returns"], 1)

    def test_popular_lists_most_lent_books_first_with_ties_by_id(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        self.lend(self.emma, self.bob, "2026-03-03")
        self.give_back(self.emma, on="2026-03-04")
        self.lend(self.dune, self.bob, "2026-03-05")
        _, stats = server.dispatch("GET", "/stats")
        self.assertEqual(stats["popular"], [
            {"book_id": self.dune["id"], "title": "Dune", "loans": 2},
            {"book_id": self.emma["id"], "title": "Emma", "loans": 1},
        ])

    def test_popular_has_at_most_popular_count_books(self):
        _, third = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        for book in (self.dune, self.emma, third):
            self.lend(book, self.ada, "2026-03-01")
            self.give_back(book, on="2026-03-02")
        with mock.patch.object(config, "POPULAR_COUNT", 2):
            _, stats = server.dispatch("GET", "/stats")
        self.assertEqual([p["book_id"] for p in stats["popular"]],
                         [self.dune["id"], self.emma["id"]])

    def test_popular_is_empty_when_nothing_was_lent(self):
        _, stats = server.dispatch("GET", "/stats")
        self.assertEqual(stats["popular"], [])
        self.assertEqual(stats["returns"], 0)


class TestHistoryCommand(HistorySetUp):
    def test_prints_latest_first_with_returned_or_still_out(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-04")
        self.lend(self.emma, self.ada, "2026-03-06")
        code, lines = run_cli("history", str(self.ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "2026-03-06  book %d  still out" % self.emma["id"])
        self.assertEqual(lines[1], "2026-03-01  book %d  returned 2026-03-04" % self.dune["id"])

    def test_unknown_member_prints_no_such_member_and_returns_one(self):
        code, lines = run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])


class TestStatsCommand(HistorySetUp):
    def test_prints_the_numbers(self):
        self.lend(self.dune, self.ada, "2026-03-01")
        self.give_back(self.dune, on="2026-03-02")
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 2  members 2  loans 0  returns 1", lines)


if __name__ == "__main__":
    unittest.main()
