"""Loan history and statistics."""

import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server

ON_ERROR = "on must be a date, YYYY-MM-DD"


class HistoryTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, self.bob = server.dispatch("POST", "/members", {"name": "Bob"})

    def lend(self, book, member, on=None):
        body = {"book_id": book["id"], "member_id": member["id"]}
        if on is not None:
            body["on"] = on
        status, data = server.dispatch("POST", "/loans", body)
        self.assertEqual(status, 201, data)
        return data

    def give_back(self, book, on=None):
        body = {"book_id": book["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)

    def history(self, query=""):
        return server.dispatch("GET", "/history" + query)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()


class TestReturnDay(HistoryTest):
    def test_a_return_takes_the_day_returned(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        status, data = self.give_back(self.dune, on="2026-01-05")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.dune["id"])
        self.assertEqual(models.LOANS, [])

    def test_the_day_returned_is_today_by_default(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        status, _ = self.give_back(self.dune)
        self.assertEqual(status, 200)
        _, entries = self.history()
        self.assertEqual(entries[0]["returned"], date.today().isoformat())

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        for bad in ["2026-1-5", "01/02/2026", "2026-02-30", "", "tomorrow", 20260105]:
            status, data = self.give_back(self.dune, on=bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data["error"], ON_ERROR, bad)
        self.assertEqual(len(models.LOANS), 1)
        _, entries = self.history()
        self.assertIsNone(entries[0]["returned"])


class TestHistoryRoute(HistoryTest):
    def test_history_lists_each_loan_latest_first(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-05")
        self.lend(self.emma, self.bob, on="2026-02-01")
        status, entries = self.history()
        self.assertEqual(status, 200)
        self.assertEqual(len(entries), 2)
        first, second = entries[0], entries[1]
        self.assertEqual((first["book_id"], first["member_id"]), (self.emma["id"], self.bob["id"]))
        self.assertEqual(first["lent"], "2026-02-01")
        self.assertIsNone(first["returned"])
        self.assertEqual((second["book_id"], second["member_id"]), (self.dune["id"], self.ada["id"]))
        self.assertEqual(second["lent"], "2026-01-01")
        self.assertEqual(second["returned"], "2026-01-05")

    def test_a_book_lent_again_gives_a_second_entry(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        self.lend(self.dune, self.bob, on="2026-01-03")
        _, entries = self.history()
        self.assertEqual([e["member_id"] for e in entries], [self.bob["id"], self.ada["id"]])
        self.assertEqual(entries[1]["returned"], "2026-01-02")
        self.assertIsNone(entries[0]["returned"])

    def test_member_and_book_filters(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        self.lend(self.emma, self.bob, on="2026-01-03")
        _, by_member = self.history("?member_id=%d" % self.bob["id"])
        self.assertEqual([e["book_id"] for e in by_member], [self.emma["id"]])
        _, by_book = self.history("?book_id=%d" % self.dune["id"])
        self.assertEqual([e["member_id"] for e in by_book], [self.ada["id"]])
        _, none = self.history("?member_id=999")
        self.assertEqual(none, [])

    def test_at_most_history_limit_entries_the_latest(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            for day in ["2026-01-01", "2026-01-02", "2026-01-03"]:
                self.lend(self.dune, self.ada, on=day)
                self.give_back(self.dune, on=day)
            _, entries = self.history()
        self.assertEqual([e["lent"] for e in entries], ["2026-01-03", "2026-01-02"])

    def test_the_default_limit_is_50(self):
        self.assertEqual(config.HISTORY_LIMIT, 50)
        for day in range(1, 52):
            self.lend(self.dune, self.ada, on="2026-01-%02d" % min(day, 28))
            self.give_back(self.dune)
        _, entries = self.history()
        self.assertEqual(len(entries), 50)

    def test_the_history_is_kept_after_the_loans_end(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        self.assertEqual(models.LOANS, [])
        _, entries = self.history()
        self.assertEqual(len(entries), 1)


class TestStatsRoute(HistoryTest):
    def test_stats_with_no_loans(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(data["books"], 2)
        self.assertEqual(data["members"], 2)
        self.assertEqual(data["loans"], 0)
        self.assertEqual(data["returns"], 0)
        self.assertEqual(data["popular"], [])

    def test_stats_count_out_books_and_returns(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.lend(self.emma, self.bob, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        _, data = server.dispatch("GET", "/stats")
        self.assertEqual(data["loans"], 1)
        self.assertEqual(data["returns"], 1)

    def test_popular_lists_the_most_lent_books_first(self):
        for _ in range(2):
            self.lend(self.emma, self.ada, on="2026-01-01")
            self.give_back(self.emma, on="2026-01-02")
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        _, data = server.dispatch("GET", "/stats")
        popular = data["popular"]
        self.assertEqual(popular[0], {"book_id": self.emma["id"], "title": "Emma", "loans": 2})
        self.assertEqual(popular[1], {"book_id": self.dune["id"], "title": "Dune", "loans": 1})
        self.assertEqual(len(popular), 2)  # only books lent at least once

    def test_popular_ties_go_by_book_id(self):
        self.lend(self.emma, self.ada, on="2026-01-01")
        self.give_back(self.emma, on="2026-01-02")
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        _, data = server.dispatch("GET", "/stats")
        ids = [p["book_id"] for p in data["popular"]]
        self.assertEqual(ids, sorted(ids))

    def test_popular_is_at_most_popular_count(self):
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            self.lend(self.emma, self.ada, on="2026-01-01")
            self.give_back(self.emma, on="2026-01-02")
            self.lend(self.dune, self.ada, on="2026-01-01")
            _, data = server.dispatch("GET", "/stats")
        self.assertEqual([p["book_id"] for p in data["popular"]], [self.dune["id"]])

    def test_the_default_popular_count_is_3(self):
        self.assertEqual(config.POPULAR_COUNT, 3)


class TestHistoryCommand(HistoryTest):
    def test_history_prints_latest_first(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-05")
        self.lend(self.emma, self.ada, on="2026-02-01")
        code, lines = self.run_cli("history", str(self.ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "2026-02-01  book %d  still out" % self.emma["id"])
        self.assertEqual(lines[1], "2026-01-01  book %d  returned 2026-01-05" % self.dune["id"])

    def test_history_of_an_unknown_member(self):
        code, lines = self.run_cli("history", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_history_needs_a_member(self):
        code, _ = self.run_cli("history")
        self.assertEqual(code, 1)

    def test_history_has_a_help_text(self):
        _, text = cli.COMMANDS["history"]
        self.assertIn("MEMBER_ID", text)


class TestStatsCommand(HistoryTest):
    def test_stats_prints_the_numbers(self):
        self.lend(self.dune, self.ada, on="2026-01-01")
        self.lend(self.emma, self.bob, on="2026-01-01")
        self.give_back(self.dune, on="2026-01-02")
        code, lines = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 2  members 2  loans 1  returns 1", lines)

    def test_stats_has_a_help_text(self):
        _, text = cli.COMMANDS["stats"]
        self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
