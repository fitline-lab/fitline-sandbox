import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class LoanHistoryTestCase(unittest.TestCase):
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
        target = "/history" + (("?" + query) if query else "")
        status, data = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return data


class TestReturnDay(LoanHistoryTestCase):
    def test_return_with_a_day_records_it(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        status, _ = self.give_back(self.dune, on="2026-12-05")
        self.assertEqual(status, 200)
        self.assertEqual(self.history()[0]["returned"], "2026-12-05")

    def test_return_without_a_day_uses_today(self):
        self.lend(self.dune, self.ada)
        self.give_back(self.dune)
        self.assertEqual(self.history()[0]["returned"], models.today().isoformat())

    def test_a_bad_day_is_400_and_the_book_stays_lent(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        for bad in ("2026-13-01", "27/12/2026", 20261227, "2026-02-30"):
            status, data = self.give_back(self.dune, on=bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual([(l["book_id"], l["member_id"]) for l in loans],
                         [(self.dune["id"], self.ada["id"])])
        self.assertIsNone(self.history()[0]["returned"])

    def test_return_of_a_book_not_out_is_still_404(self):
        self.assertEqual(self.give_back(self.dune, on="2026-12-05"),
                         (404, {"error": "the book is not out"}))


class TestHistoryRoute(LoanHistoryTestCase):
    def test_entries_latest_first_with_returned_null_while_out(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-03")
        self.lend(self.dune, self.bob, on="2026-12-10")
        self.lend(self.emma, self.ada, on="2026-12-11")
        entries = self.history()
        self.assertEqual([(e["book_id"], e["member_id"]) for e in entries],
                         [(self.emma["id"], self.ada["id"]),
                          (self.dune["id"], self.bob["id"]),
                          (self.dune["id"], self.ada["id"])])
        self.assertEqual(entries[0]["lent"], "2026-12-11")
        self.assertIsNone(entries[0]["returned"])
        self.assertIsNone(entries[1]["returned"])
        self.assertEqual(entries[2]["lent"], "2026-12-01")
        self.assertEqual(entries[2]["returned"], "2026-12-03")

    def test_each_entry_has_the_four_fields(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        entry = self.history()[0]
        for key in ("book_id", "member_id", "lent", "returned"):
            self.assertIn(key, entry)

    def test_history_is_kept_after_the_book_is_returned(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-02")
        self.assertEqual(len(self.history()), 1)
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans, [])

    def test_filter_by_member(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.lend(self.emma, self.bob, on="2026-12-02")
        entries = self.history("member_id=%d" % self.bob["id"])
        self.assertEqual([e["book_id"] for e in entries], [self.emma["id"]])

    def test_filter_by_book(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-02")
        self.lend(self.dune, self.bob, on="2026-12-03")
        self.lend(self.emma, self.ada, on="2026-12-04")
        entries = self.history("book_id=%d" % self.dune["id"])
        self.assertEqual([e["member_id"] for e in entries], [self.bob["id"], self.ada["id"]])

    def test_filter_by_member_and_book(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.lend(self.emma, self.ada, on="2026-12-02")
        self.give_back(self.dune, on="2026-12-02")
        self.lend(self.dune, self.bob, on="2026-12-03")
        entries = self.history("member_id=%d&book_id=%d" % (self.ada["id"], self.dune["id"]))
        self.assertEqual([(e["book_id"], e["member_id"]) for e in entries],
                         [(self.dune["id"], self.ada["id"])])

    def test_empty_history_is_an_empty_list(self):
        self.assertEqual(self.history(), [])

    def test_at_most_history_limit_entries_the_latest(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            self.lend(self.dune, self.ada, on="2026-12-01")
            self.give_back(self.dune, on="2026-12-02")
            self.lend(self.dune, self.bob, on="2026-12-03")
            self.give_back(self.dune, on="2026-12-04")
            self.lend(self.emma, self.ada, on="2026-12-05")
            entries = self.history()
            self.assertEqual([e["lent"] for e in entries], ["2026-12-05", "2026-12-03"])

    def test_limit_applies_after_the_filter(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 1):
            self.lend(self.dune, self.ada, on="2026-12-01")
            self.lend(self.emma, self.bob, on="2026-12-02")
            self.give_back(self.emma, on="2026-12-02")
            self.lend(self.emma, self.ada, on="2026-12-03")
            entries = self.history("member_id=%d" % self.ada["id"])
            self.assertEqual([e["lent"] for e in entries], ["2026-12-03"])


class TestStatsRoute(LoanHistoryTestCase):
    def stats(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        return data

    def test_counts(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-02")
        self.lend(self.emma, self.bob, on="2026-12-03")
        data = self.stats()
        self.assertEqual(data["books"], 2)
        self.assertEqual(data["members"], 2)
        self.assertEqual(data["loans"], 1)
        self.assertEqual(data["returns"], 1)

    def test_popular_only_books_lent_most_first(self):
        self.lend(self.emma, self.ada, on="2026-12-01")
        self.give_back(self.emma, on="2026-12-02")
        self.lend(self.dune, self.ada, on="2026-12-03")
        self.give_back(self.dune, on="2026-12-04")
        self.lend(self.dune, self.bob, on="2026-12-05")
        popular = self.stats()["popular"]
        self.assertEqual(popular[0], {"book_id": self.dune["id"], "title": "Dune", "loans": 2})
        self.assertEqual(popular[1], {"book_id": self.emma["id"], "title": "Emma", "loans": 1})
        self.assertEqual(len(popular), 2)

    def test_equal_counts_ordered_by_book_id(self):
        _, third = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        self.lend(third, self.ada, on="2026-12-01")
        self.give_back(third, on="2026-12-02")
        self.lend(self.emma, self.ada, on="2026-12-03")
        self.give_back(self.emma, on="2026-12-04")
        self.lend(self.dune, self.ada, on="2026-12-05")
        ids = [p["book_id"] for p in self.stats()["popular"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(ids[0], self.dune["id"])

    def test_at_most_popular_count(self):
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            self.lend(self.emma, self.ada, on="2026-12-01")
            self.lend(self.dune, self.bob, on="2026-12-02")
            self.assertEqual(len(self.stats()["popular"]), 1)

    def test_no_loans_means_no_popular_books(self):
        data = self.stats()
        self.assertEqual(data["popular"], [])
        self.assertEqual(data["returns"], 0)
        self.assertEqual(data["loans"], 0)


class TestHistoryCommand(LoanHistoryTestCase):
    def test_lines_latest_first(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-03")
        self.lend(self.emma, self.ada, on="2026-12-10")
        code, lines = run_cli("history", str(self.ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "2026-12-10  book %d  still out" % self.emma["id"])
        self.assertEqual(lines[1], "2026-12-01  book %d  returned 2026-12-03" % self.dune["id"])
        self.assertEqual(len(lines), 2)

    def test_unknown_member(self):
        code, lines = run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_member_with_no_loans(self):
        code, lines = run_cli("history", str(self.bob["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no loans"])

    def test_help_is_listed(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("history:") for line in lines))


class TestStatsCommand(LoanHistoryTestCase):
    def test_line(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.give_back(self.dune, on="2026-12-02")
        self.lend(self.emma, self.bob, on="2026-12-03")
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "books 2  members 2  loans 1  returns 1")

    def test_help_is_listed(self):
        code, lines = run_cli()
        self.assertTrue(any(line.strip().startswith("stats:") for line in lines))


class TestResetClearsHistory(LoanHistoryTestCase):
    def test_reset_empties_the_history_store(self):
        self.lend(self.dune, self.ada, on="2026-12-01")
        self.assertIn(models.HISTORY, models.STORES)
        models.reset()
        self.assertEqual(models.HISTORY, [])
        self.assertEqual(models.returns_count(), 0)


if __name__ == "__main__":
    unittest.main()
