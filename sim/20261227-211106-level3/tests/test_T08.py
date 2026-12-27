import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book_id, member_id, on=None):
    body = {"book_id": book_id, "member_id": member_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/loans", body)


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def history(query=""):
    return server.dispatch("GET", "/history" + query, None)


class TestSettings(unittest.TestCase):
    def test_history_limit_and_popular_count_are_in_config(self):
        self.assertEqual(config.HISTORY_LIMIT, 50)
        self.assertEqual(config.POPULAR_COUNT, 3)


class TestReturnDay(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_return_with_a_day_records_that_day(self):
        book, ada = new_book(), new_member()
        lend(book["id"], ada["id"], "2026-01-05")
        status, data = give_back(book["id"], "2026-01-10")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        _, rows = history()
        self.assertEqual(rows[0]["returned"], "2026-01-10")

    def test_return_without_a_day_records_today(self):
        book, ada = new_book(), new_member()
        lend(book["id"], ada["id"], "2026-01-05")
        with mock.patch.object(models, "today", return_value=datetime.date(2026, 2, 1)):
            give_back(book["id"])
        _, rows = history()
        self.assertEqual(rows[0]["returned"], "2026-02-01")

    def test_a_bad_day_is_refused_and_the_book_stays_lent(self):
        book, ada = new_book(), new_member()
        lend(book["id"], ada["id"], "2026-01-05")
        for bad in ("2026-13-01", "yesterday", 20260110, ""):
            status, data = give_back(book["id"], bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertTrue(models.is_out(book["id"]))
        _, rows = history()
        self.assertIsNone(rows[0]["returned"])


class TestHistoryRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_history_lists_latest_made_first_with_null_while_out(self):
        dune, emma = new_book("Dune"), new_book("Emma")
        ada, bob = new_member("Ada"), new_member("Bob")
        lend(dune["id"], ada["id"], "2026-01-01")
        give_back(dune["id"], "2026-01-03")
        lend(emma["id"], bob["id"], "2026-01-04")
        status, rows = history()
        self.assertEqual(status, 200)
        self.assertEqual([r["book_id"] for r in rows], [emma["id"], dune["id"]])
        self.assertEqual(rows[0]["member_id"], bob["id"])
        self.assertEqual(rows[0]["lent"], "2026-01-04")
        self.assertIsNone(rows[0]["returned"])
        self.assertEqual(rows[1]["returned"], "2026-01-03")
        for row in rows:
            self.assertTrue({"book_id", "member_id", "lent", "returned"} <= set(row))

    def test_empty_history_is_an_empty_list(self):
        self.assertEqual(history(), (200, []))

    def test_member_and_book_filters(self):
        dune, emma = new_book("Dune"), new_book("Emma")
        ada, bob = new_member("Ada"), new_member("Bob")
        lend(dune["id"], ada["id"], "2026-01-01")
        give_back(dune["id"], "2026-01-02")
        lend(emma["id"], bob["id"], "2026-01-03")
        _, rows = history("?member_id=%d" % ada["id"])
        self.assertEqual([r["book_id"] for r in rows], [dune["id"]])
        _, rows = history("?book_id=%d" % emma["id"])
        self.assertEqual([r["member_id"] for r in rows], [bob["id"]])
        _, rows = history("?member_id=%d&book_id=%d" % (bob["id"], dune["id"]))
        self.assertEqual(rows, [])

    def test_at_most_history_limit_entries_the_latest(self):
        book, ada = new_book(), new_member()
        for day in range(1, 6):
            lend(book["id"], ada["id"], "2026-01-%02d" % day)
            give_back(book["id"], "2026-01-%02d" % day)
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, rows = history()
        self.assertEqual([r["lent"] for r in rows], ["2026-01-05", "2026-01-04"])


class TestStatsRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_counts(self):
        dune, emma = new_book("Dune"), new_book("Emma")
        ada, bob = new_member("Ada"), new_member("Bob")
        lend(dune["id"], ada["id"], "2026-01-01")
        give_back(dune["id"], "2026-01-02")
        lend(emma["id"], bob["id"], "2026-01-03")
        status, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(status, 200)
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]),
                         (2, 2, 1, 1))
        self.assertIsInstance(data["popular"], list)

    def test_popular_is_most_lent_first_ties_by_book_id(self):
        a, b, c, d = new_book("A"), new_book("B"), new_book("C"), new_book("D")
        ada = new_member()
        day = 1
        # B lent 3 times, A and C 2 times each, D once.
        for book, times in ((b, 3), (a, 2), (c, 2), (d, 1)):
            for _ in range(times):
                lend(book["id"], ada["id"], "2026-01-%02d" % day)
                give_back(book["id"], "2026-01-%02d" % day)
                day += 1
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(data["popular"], [
            {"book_id": b["id"], "title": "B", "loans": 3},
            {"book_id": a["id"], "title": "A", "loans": 2},
            {"book_id": c["id"], "title": "C", "loans": 2},
        ])

    def test_popular_is_at_most_popular_count_and_skips_unlent_books(self):
        books = [new_book("T%d" % i) for i in range(5)]
        ada = new_member()
        for i, book in enumerate(books[:4], 1):
            lend(book["id"], ada["id"], "2026-01-%02d" % i)
            give_back(book["id"], "2026-01-%02d" % i)
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(len(data["popular"]), config.POPULAR_COUNT)
        self.assertNotIn(books[4]["id"], [p["book_id"] for p in data["popular"]])

    def test_no_loans_means_no_popular(self):
        _, data = server.dispatch("GET", "/stats", None)
        self.assertEqual(data["popular"], [])
        self.assertEqual(data["returns"], 0)


class TestHistoryCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_history_prints_latest_first(self):
        dune, emma = new_book("Dune"), new_book("Emma")
        ada = new_member("Ada")
        lend(dune["id"], ada["id"], "2026-01-01")
        give_back(dune["id"], "2026-01-03")
        lend(emma["id"], ada["id"], "2026-01-04")
        code, lines = run_cli("history", str(ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2026-01-04  book %d  still out" % emma["id"],
            "2026-01-01  book %d  returned 2026-01-03" % dune["id"],
        ])

    def test_unknown_member_prints_no_such_member_and_fails(self):
        code, lines = run_cli("history", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_history_has_a_help_text(self):
        self.assertIn("history", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["history"][1])


class TestStatsCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_stats_prints_the_counts(self):
        book, ada = new_book(), new_member()
        lend(book["id"], ada["id"], "2026-01-01")
        give_back(book["id"], "2026-01-02")
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 1  members 1  loans 0  returns 1", lines)

    def test_stats_has_a_help_text(self):
        self.assertIn("stats", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["stats"][1])


class TestStores(unittest.TestCase):
    def test_history_is_a_store_that_reset_empties(self):
        self.assertIn(models.HISTORY, models.STORES)
        models.reset()
        new_book_id = new_book()["id"]
        lend(new_book_id, new_member()["id"], "2026-01-01")
        self.assertTrue(models.HISTORY)
        models.reset()
        self.assertEqual(models.HISTORY, [])


if __name__ == "__main__":
    unittest.main()
