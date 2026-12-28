import io
import unittest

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


def lend(book, member, on="2026-01-01"):
    return server.dispatch(
        "POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": on})


def give_back(book, on=None):
    body = {"book_id": book["id"]}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


class TestReturnDay(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_return_records_the_day_given(self):
        book, member = new_book(), new_member()
        lend(book, member)
        status, data = give_back(book, "2026-01-05")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        history = server.dispatch("GET", "/history")[1]
        self.assertEqual(history[0]["returned"], "2026-01-05")

    def test_a_return_without_a_day_is_today(self):
        book, member = new_book(), new_member()
        lend(book, member)
        give_back(book)
        history = server.dispatch("GET", "/history")[1]
        self.assertEqual(history[0]["returned"], models.today())

    def test_a_bad_day_is_refused_and_the_book_stays_lent(self):
        book, member = new_book(), new_member()
        lend(book, member)
        for bad in ("2026-13-01", "tomorrow", 20260105, "2026-1-5"):
            status, data = give_back(book, bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertIsNotNone(models.find_loan(book["id"]))
        self.assertEqual(server.dispatch("GET", "/history")[1][0]["returned"], None)


class TestHistory(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_history_lists_loans_latest_first_with_null_while_out(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        first, second = new_book("A"), new_book("B")
        lend(first, ada, "2026-01-01")
        lend(second, bob, "2026-02-01")
        give_back(first, "2026-01-10")
        status, data = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        self.assertEqual([(h["book_id"], h["member_id"], h["lent"], h["returned"]) for h in data],
                         [(second["id"], bob["id"], "2026-02-01", None),
                          (first["id"], ada["id"], "2026-01-01", "2026-01-10")])

    def test_history_filters_by_member_and_by_book(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        a, b = new_book("A"), new_book("B")
        lend(a, ada)
        give_back(a)
        lend(b, bob)
        by_member = server.dispatch("GET", "/history?member_id=%d" % bob["id"])[1]
        self.assertEqual([h["book_id"] for h in by_member], [b["id"]])
        by_book = server.dispatch("GET", "/history?book_id=%d" % a["id"])[1]
        self.assertEqual([h["member_id"] for h in by_book], [ada["id"]])

    def test_history_keeps_the_latest_entries_up_to_the_limit(self):
        old = config.HISTORY_LIMIT
        self.addCleanup(setattr, config, "HISTORY_LIMIT", old)
        config.HISTORY_LIMIT = 2
        member = new_member()
        books = [new_book("Book %d" % i) for i in range(3)]
        for book in books:
            lend(book, member)
            give_back(book)
        data = server.dispatch("GET", "/history")[1]
        self.assertEqual([h["book_id"] for h in data], [books[2]["id"], books[1]["id"]])

    def test_a_loan_made_once_appears_once_even_after_renewal(self):
        member, book = new_member(), new_book()
        lend(book, member)
        server.dispatch("POST", "/loans/renew", {"book_id": book["id"]})
        self.assertEqual(len(server.dispatch("GET", "/history")[1]), 1)

    def test_a_bad_member_id_in_the_query_is_refused(self):
        status, data = server.dispatch("GET", "/history?member_id=x")
        self.assertEqual(status, 400)
        self.assertIn("error", data)


class TestStats(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_stats_counts_books_members_loans_and_returns(self):
        ada = new_member("Ada")
        new_member("Bob")
        book = new_book()
        new_book("Other")
        lend(book, ada)
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]),
                         (2, 2, 1, 0))
        give_back(book)
        data = server.dispatch("GET", "/stats")[1]
        self.assertEqual((data["loans"], data["returns"]), (0, 1))

    def test_popular_lists_books_lent_most_first_ties_by_id(self):
        ada = new_member()
        a, b, c = new_book("A"), new_book("B"), new_book("C")
        new_book("never lent")
        for book, times in ((c, 1), (b, 2), (a, 2)):
            for _ in range(times):
                lend(book, ada)
                give_back(book)
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual([(p["book_id"], p["title"], p["loans"]) for p in popular],
                         [(a["id"], "A", 2), (b["id"], "B", 2), (c["id"], "C", 1)])

    def test_popular_is_limited_to_popular_count(self):
        old = config.POPULAR_COUNT
        self.addCleanup(setattr, config, "POPULAR_COUNT", old)
        config.POPULAR_COUNT = 1
        ada = new_member()
        for title in ("A", "B"):
            book = new_book(title)
            lend(book, ada)
            give_back(book)
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual(len(popular), 1)

    def test_popular_is_empty_when_nothing_was_lent(self):
        new_book()
        self.assertEqual(server.dispatch("GET", "/stats")[1]["popular"], [])


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_history_command_prints_latest_first(self):
        ada = new_member("Ada")
        a, b = new_book("A"), new_book("B")
        lend(a, ada, "2026-01-01")
        give_back(a, "2026-01-03")
        lend(b, ada, "2026-02-01")
        code, lines = run_cli("history", str(ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "2026-02-01  book %d  still out" % b["id"])
        self.assertEqual(lines[1], "2026-01-01  book %d  returned 2026-01-03" % a["id"])

    def test_history_command_refuses_an_unknown_member(self):
        code, lines = run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_stats_command_prints_the_counts(self):
        ada = new_member("Ada")
        book = new_book()
        lend(book, ada)
        give_back(book)
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("books 1  members 1  loans 0  returns 1"))

    def test_the_new_commands_have_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("history:") for line in lines))
        self.assertTrue(any(line.strip().startswith("stats:") for line in lines))


if __name__ == "__main__":
    unittest.main()
