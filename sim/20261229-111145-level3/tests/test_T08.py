import io
import unittest

from shelf import cli, config, models, server


def run_cli(*args):
    out = io.StringIO()
    code = cli.main(list(args), out)
    return code, out.getvalue().splitlines()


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

    def lend(self, book, member, on=None):
        body = {"book_id": book["id"], "member_id": member["id"]}
        if on is not None:
            body["on"] = on
        status, data = server.dispatch("POST", "/loans", body)
        self.assertEqual(status, 201)
        return data

    def give_back(self, book, on=None):
        body = {"book_id": book["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)

    def history(self, query=""):
        status, data = server.dispatch("GET", "/history" + query)
        self.assertEqual(status, 200)
        return data

    # Returns with a day

    def test_return_takes_the_day_given(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member, on="2026-12-01")
        status, data = self.give_back(book, on="2026-12-10")
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        history = self.history()
        self.assertEqual(history[0]["returned"], "2026-12-10")

    def test_return_without_a_day_is_today(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member, on="2026-12-01")
        self.give_back(book)
        today = models.date.today().isoformat()
        self.assertEqual(self.history()[0]["returned"], today)

    def test_a_bad_day_is_refused_and_the_book_stays_lent(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member)
        for bad in ("2026-13-01", "tomorrow", 20261201, "2026-12-1"):
            status, data = self.give_back(book, on=bad)
            self.assertEqual(status, 400)
            self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertIsNotNone(models.find_loan(book["id"]))
        self.assertIsNone(self.history()[0]["returned"])

    # History

    def test_history_lists_the_latest_loan_first(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member, on="2026-12-01")
        self.give_back(book, on="2026-12-05")
        other = self.add_book("Emma")
        self.lend(other, member, on="2026-12-06")
        history = self.history()
        self.assertEqual([(h["book_id"], h["member_id"]) for h in history],
                         [(other["id"], member["id"]), (book["id"], member["id"])])
        self.assertEqual(history[0]["lent"], "2026-12-06")
        self.assertIsNone(history[0]["returned"])
        self.assertEqual(history[1]["lent"], "2026-12-01")
        self.assertEqual(history[1]["returned"], "2026-12-05")

    def test_history_keeps_loans_after_the_book_comes_back(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member)
        self.give_back(book)
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])
        self.assertEqual(len(self.history()), 1)

    def test_history_filters_by_member_and_by_book(self):
        book, other_book = self.add_book(), self.add_book("Emma")
        ada, ben = self.add_member("Ada"), self.add_member("Ben")
        self.lend(book, ada)
        self.give_back(book)
        self.lend(other_book, ben)
        self.lend(book, ben)
        by_member = self.history("?member_id=%d" % ada["id"])
        self.assertEqual([h["book_id"] for h in by_member], [book["id"]])
        by_book = self.history("?book_id=%d" % book["id"])
        self.assertEqual([h["member_id"] for h in by_book], [ben["id"], ada["id"]])
        both = self.history("?book_id=%d&member_id=%d" % (other_book["id"], ben["id"]))
        self.assertEqual(len(both), 1)

    def test_history_gives_at_most_history_limit_the_latest(self):
        config.HISTORY_LIMIT = 2
        book, member = self.add_book(), self.add_member()
        for day in ("01", "02", "03"):
            self.lend(book, member, on="2026-12-%s" % day)
            self.give_back(book, on="2026-12-%s" % day)
        history = self.history()
        self.assertEqual([h["lent"] for h in history], ["2026-12-03", "2026-12-02"])

    def test_history_limit_is_read_when_used(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member)
        config.HISTORY_LIMIT = 0
        self.assertEqual(self.history(), [])

    def test_a_bad_filter_number_is_refused(self):
        status, data = server.dispatch("GET", "/history?member_id=ada")
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    # Stats

    def test_stats_counts_the_library(self):
        book, other = self.add_book(), self.add_book("Emma")
        member = self.add_member()
        self.lend(book, member)
        self.give_back(book)
        self.lend(other, member)
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(data["books"], 2)
        self.assertEqual(data["members"], 1)
        self.assertEqual(data["loans"], 1)
        self.assertEqual(data["returns"], 1)

    def test_popular_is_the_books_lent_most_often(self):
        config.POPULAR_COUNT = 2
        dune, emma, rest = self.add_book("Dune"), self.add_book("Emma"), self.add_book("Rest")
        ada, ben = self.add_member("Ada"), self.add_member("Ben")
        for member in (ada, ben):
            self.lend(emma, member)
            self.give_back(emma)
        self.lend(dune, ada)
        self.give_back(dune)
        self.lend(rest, ada)  # lent once, but not in the top two
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual([p["book_id"] for p in popular], [emma["id"], dune["id"]])
        self.assertEqual(popular[0]["loans"], 2)
        self.assertEqual(popular[0]["title"], "Emma")
        self.assertEqual(popular[1]["loans"], 1)

    def test_popular_ties_go_by_book_id_and_skip_books_never_lent(self):
        config.POPULAR_COUNT = 5
        first, second = self.add_book("First"), self.add_book("Second")
        self.add_book("Never")
        member = self.add_member()
        self.lend(second, member)
        self.give_back(second)
        self.lend(first, member)
        self.give_back(first)
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual([p["book_id"] for p in popular], [first["id"], second["id"]])

    def test_popular_keeps_the_title_of_a_removed_book(self):
        book, member = self.add_book("Gone"), self.add_member()
        self.lend(book, member)
        self.give_back(book)
        server.dispatch("POST", "/books/remove", {"id": book["id"]})
        popular = server.dispatch("GET", "/stats")[1]["popular"]
        self.assertEqual(popular[0]["title"], "Gone")

    # Command line

    def test_history_command_lists_loans_latest_first(self):
        book, other = self.add_book(), self.add_book("Emma")
        member = self.add_member("Ada")
        self.lend(book, member, on="2026-12-01")
        self.give_back(book, on="2026-12-09")
        self.lend(other, member, on="2026-12-10")
        code, lines = run_cli("history", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2026-12-10  book %d  still out" % other["id"],
            "2026-12-01  book %d  returned 2026-12-09" % book["id"],
        ])

    def test_history_command_refuses_an_unknown_member(self):
        code, lines = run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_stats_command_prints_the_counts(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member)
        self.give_back(book)
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("books 1  members 1  loans 0  returns 1"), lines)

    def test_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("history", text)
        self.assertIn("stats", text)

    def test_reset_empties_the_history(self):
        book, member = self.add_book(), self.add_member()
        self.lend(book, member)
        models.reset()
        self.assertEqual(self.history(), [])
        self.assertEqual(server.dispatch("GET", "/stats")[1]["popular"], [])


if __name__ == "__main__":
    unittest.main()
