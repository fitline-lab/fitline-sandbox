import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def add_book(title):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "A"})
    return book["id"]


def add_member(name):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend(book_id, member_id, on=None):
    body = {"book_id": book_id, "member_id": member_id}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return loan


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestReturnDay(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_return_takes_on_as_the_day_of_the_return(self):
        book = add_book("Dune")
        lend(book, add_member("Ada"), on="2026-01-10")
        status, _ = give_back(book, on="2026-01-12")
        self.assertEqual(status, 200)
        history = server.dispatch("GET", "/history")[1]
        self.assertEqual(history[0]["returned"], "2026-01-12")

    def test_return_without_on_is_returned_today(self):
        book = add_book("Dune")
        lend(book, add_member("Ada"))
        give_back(book)
        history = server.dispatch("GET", "/history")[1]
        self.assertEqual(history[0]["returned"], date.today().isoformat())

    def test_bad_on_is_400_and_the_book_stays_lent(self):
        book = add_book("Dune")
        lend(book, add_member("Ada"))
        for bad in ["2026-02-30", "10/01/2026", "tomorrow", 5]:
            status, data = give_back(book, on=bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(server.dispatch("GET", "/loans")[1][0]["book_id"], book)
        self.assertEqual(server.dispatch("GET", "/history")[1][0]["returned"], None)


class TestHistoryRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_one_entry_per_loan_latest_first_with_null_while_out(self):
        dune = add_book("Dune")
        emma = add_book("Emma")
        ada = add_member("Ada")
        lend(dune, ada, on="2026-01-01")
        give_back(dune, on="2026-01-05")
        lend(dune, ada, on="2026-02-01")
        lend(emma, ada, on="2026-03-01")
        status, entries = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(e["book_id"], e["member_id"], e["lent"], e["returned"]) for e in entries],
            [
                (emma, ada, "2026-03-01", None),
                (dune, ada, "2026-02-01", None),
                (dune, ada, "2026-01-01", "2026-01-05"),
            ],
        )

    def test_filters_by_member_and_by_book(self):
        dune = add_book("Dune")
        emma = add_book("Emma")
        ada = add_member("Ada")
        bob = add_member("Bob")
        lend(dune, ada, on="2026-01-01")
        give_back(dune, on="2026-01-02")
        lend(emma, bob, on="2026-01-03")
        status, by_member = server.dispatch("GET", "/history?member_id=%d" % bob)
        self.assertEqual(status, 200)
        self.assertEqual([e["book_id"] for e in by_member], [emma])
        _, by_book = server.dispatch("GET", "/history?book_id=%d" % dune)
        self.assertEqual([e["member_id"] for e in by_book], [ada])

    def test_at_most_history_limit_entries_the_latest(self):
        ada = add_member("Ada")
        books = [add_book("Book %d" % i) for i in range(4)]
        for book in books:
            lend(book, ada)
            give_back(book)  # MAX_LOANS caps the loans out at once
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, entries = server.dispatch("GET", "/history")
        self.assertEqual([e["book_id"] for e in entries], [books[3], books[2]])


class TestStats(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_counts(self):
        dune = add_book("Dune")
        add_book("Emma")
        ada = add_member("Ada")
        lend(dune, ada)
        give_back(dune)
        lend(dune, ada)
        status, stats = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(stats["books"], 2)
        self.assertEqual(stats["members"], 1)
        self.assertEqual(stats["loans"], 1)
        self.assertEqual(stats["returns"], 1)

    def test_popular_books_most_lent_first_equal_ones_by_id(self):
        a = add_book("A book")
        b = add_book("B book")
        c = add_book("C book")
        add_book("Never lent")
        ada = add_member("Ada")
        for _ in range(2):
            lend(b, ada)
            give_back(b)
        lend(c, ada)
        give_back(c)
        lend(a, ada)
        give_back(a)
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual(
            [(p["book_id"], p["title"], p["loans"]) for p in popular],
            [(b, "B book", 2), (a, "A book", 1), (c, "C book", 1)],
        )

    def test_popular_is_at_most_popular_count(self):
        ada = add_member("Ada")
        for i in range(3):
            book = add_book("Book %d" % i)
            lend(book, ada)
            give_back(book)
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual(len(popular), 1)


class TestHistoryCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lists_latest_first_with_returned_or_still_out(self):
        dune = add_book("Dune")
        emma = add_book("Emma")
        ada = add_member("Ada")
        lend(dune, ada, on="2026-01-01")
        give_back(dune, on="2026-01-09")
        lend(emma, ada, on="2026-02-01")
        code, lines = run_cli("history", str(ada))
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2026-02-01  book %d  still out" % emma,
            "2026-01-01  book %d  returned 2026-01-09" % dune,
        ])

    def test_unknown_member(self):
        code, lines = run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_help_text_is_listed(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("history:") for line in lines))
        self.assertTrue(any(line.strip().startswith("stats:") for line in lines))


class TestStatsCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_prints_the_counts(self):
        dune = add_book("Dune")
        ada = add_member("Ada")
        lend(dune, ada)
        give_back(dune)
        lend(dune, ada)
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("books 1  members 1  loans 1  returns 1"), lines)


class TestRouteTable(unittest.TestCase):
    def test_new_routes_are_in_the_table(self):
        routes = {(m, p) for m, p, _ in server.routes.ROUTES}
        self.assertIn(("GET", "/history"), routes)
        self.assertIn(("GET", "/stats"), routes)


if __name__ == "__main__":
    unittest.main()
