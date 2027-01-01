import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def add_book(title, author="Someone"):
    status, data = server.dispatch("POST", "/books", {"title": title, "author": author})
    assert status == 201, data
    return data["id"]


def add_member(name):
    status, data = server.dispatch("POST", "/members", {"name": name})
    assert status == 201, data
    return data["id"]


def lend(book_id, member_id, on=None):
    body = {"book_id": book_id, "member_id": member_id}
    if on is not None:
        body["on"] = on
    status, data = server.dispatch("POST", "/loans", body)
    assert status == 201, data
    return data


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def history(query=""):
    target = "/history" + ("?" + query if query else "")
    return server.dispatch("GET", target)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestReturnOn(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = add_book("Dune")
        self.ada = add_member("Ada")
        lend(self.book, self.ada, "2027-01-02")

    def test_return_records_the_given_day(self):
        status, data = give_back(self.book, "2027-01-05")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book)
        _, entries = history()
        self.assertEqual(entries[0]["returned"], "2027-01-05")

    def test_return_without_on_uses_today(self):
        status, _ = give_back(self.book)
        self.assertEqual(status, 200)
        _, entries = history()
        self.assertEqual(entries[0]["returned"], date.today().isoformat())

    def test_bad_day_is_400_and_the_book_stays_lent(self):
        for bad in ("2027-13-01", "yesterday", "2027/01/05", 20270105, ""):
            with self.subTest(on=bad):
                status, data = give_back(self.book, bad)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
                self.assertTrue(models.is_out(self.book))
                _, entries = history()
                self.assertIsNone(entries[0]["returned"])

    def test_return_of_a_book_not_out_is_still_404(self):
        give_back(self.book, "2027-01-05")
        status, data = give_back(self.book, "2027-01-06")
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "the book is not out")


class TestHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.hobbit = add_book("The Hobbit")
        self.ada = add_member("Ada")
        self.ben = add_member("Ben")
        lend(self.dune, self.ada, "2027-01-01")
        give_back(self.dune, "2027-01-03")
        lend(self.hobbit, self.ben, "2027-01-04")
        lend(self.dune, self.ada, "2027-01-10")

    def test_latest_first_with_null_while_out(self):
        status, entries = history()
        self.assertEqual(status, 200)
        self.assertEqual([(e["book_id"], e["member_id"]) for e in entries],
                         [(self.dune, self.ada), (self.hobbit, self.ben),
                          (self.dune, self.ada)])
        self.assertEqual(entries[0]["lent"], "2027-01-10")
        self.assertIsNone(entries[0]["returned"])
        self.assertEqual(entries[1]["returned"], None)
        self.assertEqual(entries[2]["lent"], "2027-01-01")
        self.assertEqual(entries[2]["returned"], "2027-01-03")

    def test_filter_by_member(self):
        _, entries = history("member_id=%d" % self.ben)
        self.assertEqual([e["book_id"] for e in entries], [self.hobbit])

    def test_filter_by_book(self):
        _, entries = history("book_id=%d" % self.dune)
        self.assertEqual(len(entries), 2)
        self.assertTrue(all(e["book_id"] == self.dune for e in entries))
        self.assertEqual(entries[0]["lent"], "2027-01-10")

    def test_filter_by_both(self):
        _, entries = history("member_id=%d&book_id=%d" % (self.ben, self.dune))
        self.assertEqual(entries, [])

    def test_a_filter_that_is_not_a_number_matches_nothing(self):
        status, entries = history("member_id=abc")
        self.assertEqual(status, 200)
        self.assertEqual(entries, [])

    def test_at_most_history_limit_latest(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, entries = history()
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["lent"], "2027-01-10")
        self.assertEqual(entries[1]["book_id"], self.hobbit)

    def test_history_keeps_loans_after_they_end(self):
        give_back(self.hobbit, "2027-01-05")
        give_back(self.dune, "2027-01-11")
        _, entries = history()
        self.assertEqual(len(entries), 3)
        self.assertEqual(entries[0]["returned"], "2027-01-11")


class TestStats(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.hobbit = add_book("The Hobbit")
        self.emma = add_book("Emma")
        self.cold = add_book("Cold House")
        self.ada = add_member("Ada")
        self.ben = add_member("Ben")

    def stats(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        return data

    def test_counts(self):
        data = self.stats()
        self.assertEqual(data["books"], 4)
        self.assertEqual(data["members"], 2)
        self.assertEqual(data["loans"], 0)
        self.assertEqual(data["returns"], 0)
        self.assertEqual(data["popular"], [])

    def test_counts_loans_out_and_returns(self):
        lend(self.dune, self.ada, "2027-01-01")
        lend(self.hobbit, self.ben, "2027-01-01")
        give_back(self.dune, "2027-01-02")
        data = self.stats()
        self.assertEqual(data["loans"], 1)
        self.assertEqual(data["returns"], 1)

    def test_popular_most_lent_first_equal_by_id_only_lent_books(self):
        for day in ("2027-01-01", "2027-01-02"):
            lend(self.hobbit, self.ada, day)
            give_back(self.hobbit, day)
        lend(self.dune, self.ben, "2027-01-03")
        give_back(self.dune, "2027-01-03")
        lend(self.emma, self.ada, "2027-01-04")
        give_back(self.emma, "2027-01-04")
        data = self.stats()
        self.assertEqual(data["popular"][0], {"book_id": self.hobbit,
                                              "title": "The Hobbit", "loans": 2})
        self.assertEqual([p["book_id"] for p in data["popular"]],
                         [self.hobbit, self.dune, self.emma])
        self.assertEqual(data["popular"][1]["loans"], 1)
        for item in data["popular"]:
            self.assertIn("title", item)

    def test_popular_is_at_most_popular_count(self):
        for book in (self.dune, self.hobbit, self.emma, self.cold):
            lend(book, self.ada, "2027-01-01")
            give_back(book, "2027-01-01")
        self.assertEqual(len(self.stats()["popular"]), config.POPULAR_COUNT)
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            self.assertEqual(len(self.stats()["popular"]), 1)


class TestHistoryCommand(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.hobbit = add_book("The Hobbit")
        self.ada = add_member("Ada")

    def test_lines_latest_first(self):
        lend(self.dune, self.ada, "2027-01-01")
        give_back(self.dune, "2027-01-03")
        lend(self.hobbit, self.ada, "2027-01-04")
        code, lines = run("history", str(self.ada))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "2027-01-04  book %d  still out" % self.hobbit)
        self.assertEqual(lines[1], "2027-01-01  book %d  returned 2027-01-03" % self.dune)

    def test_unknown_member(self):
        code, lines = run("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_missing_member_is_unknown(self):
        code, lines = run("history")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_help_text(self):
        text = cli.COMMANDS["history"][1]
        self.assertIn("MEMBER_ID", text)


class TestStatsCommand(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.ada = add_member("Ada")

    def test_line(self):
        lend(self.dune, self.ada, "2027-01-01")
        give_back(self.dune, "2027-01-02")
        code, lines = run("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 1  members 1  loans 0  returns 1", lines)

    def test_help_text(self):
        self.assertTrue(cli.COMMANDS["stats"][1])


if __name__ == "__main__":
    unittest.main()
