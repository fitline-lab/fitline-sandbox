import io
import re
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "A"})
    return book["id"]


def add_member(name):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


class TestReturnDay(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id = add_book("Dune")
        self.member_id = add_member("Ada")
        server.dispatch("POST", "/loans", {"book_id": self.book_id, "member_id": self.member_id,
                                           "on": "2026-12-01"})

    def test_a_return_takes_the_day_it_is_made_on(self):
        status, answer = server.dispatch("POST", "/returns",
                                         {"book_id": self.book_id, "on": "2026-12-10"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["book_id"], self.book_id)
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], "2026-12-10")

    def test_a_return_is_today_by_default(self):
        status, _ = server.dispatch("POST", "/returns", {"book_id": self.book_id})
        self.assertEqual(status, 200)
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], date.today().isoformat())

    def test_a_bad_on_is_refused_and_the_book_stays_lent(self):
        for bad in ("2026-13-01", "yesterday", 20261210, "2026-12-1"):
            with self.subTest(on=bad):
                self.assertEqual(
                    server.dispatch("POST", "/returns", {"book_id": self.book_id, "on": bad}),
                    (400, {"error": "on must be a date, YYYY-MM-DD"}))
                self.assertIsNotNone(models.find_loan(self.book_id))
        _, history = server.dispatch("GET", "/history")
        self.assertIsNone(history[0]["returned"])


class TestHistory(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.emma = add_book("Emma")
        self.ada = add_member("Ada")
        self.bob = add_member("Bob")

    def test_the_history_is_empty_at_first(self):
        self.assertEqual(server.dispatch("GET", "/history"), (200, []))

    def test_the_history_is_latest_first_and_open_loans_are_not_returned(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.give_back(self.dune, "2026-12-05")
        models.lend(self.emma, self.bob, on="2026-12-06")
        status, history = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        self.assertEqual([(h["book_id"], h["member_id"], h["lent"], h["returned"])
                          for h in history],
                         [(self.emma, self.bob, "2026-12-06", None),
                          (self.dune, self.ada, "2026-12-01", "2026-12-05")])

    def test_a_loan_of_the_same_book_again_is_a_new_entry(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.give_back(self.dune, "2026-12-02")
        models.lend(self.dune, self.bob, on="2026-12-03")
        _, history = server.dispatch("GET", "/history")
        self.assertEqual([(h["member_id"], h["returned"]) for h in history],
                         [(self.bob, None), (self.ada, "2026-12-02")])

    def test_the_history_filters_by_member_and_by_book(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.lend(self.emma, self.bob, on="2026-12-02")
        _, by_member = server.dispatch("GET", "/history?member_id=%d" % self.bob)
        self.assertEqual([h["book_id"] for h in by_member], [self.emma])
        _, by_book = server.dispatch("GET", "/history?book_id=%d" % self.dune)
        self.assertEqual([h["member_id"] for h in by_book], [self.ada])

    def test_a_filter_that_is_not_a_number_is_refused(self):
        status, answer = server.dispatch("GET", "/history?member_id=ada")
        self.assertEqual(status, 400)
        self.assertIn("error", answer)

    def test_the_history_is_at_most_the_limit_and_the_latest(self):
        for day in range(1, 5):
            models.lend(self.dune, self.ada, on="2026-12-0%d" % day)
            models.give_back(self.dune, "2026-12-0%d" % day)
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, history = server.dispatch("GET", "/history")
        self.assertEqual([h["lent"] for h in history], ["2026-12-04", "2026-12-03"])

    def test_the_history_store_is_emptied_by_reset(self):
        self.assertIn(models.HISTORY, models.STORES)
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.reset()
        self.assertEqual(models.HISTORY, [])


class TestStats(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.emma = add_book("Emma")
        self.kafka = add_book("Kafka")
        self.ada = add_member("Ada")
        self.bob = add_member("Bob")

    def test_the_counts_are_zero_at_first(self):
        _, stats = server.dispatch("GET", "/stats")
        self.assertEqual((stats["books"], stats["members"], stats["loans"], stats["returns"]),
                         (3, 2, 0, 0))
        self.assertEqual(stats["popular"], [])

    def test_the_counts_follow_the_loans_and_returns(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.lend(self.emma, self.bob, on="2026-12-01")
        models.give_back(self.dune, "2026-12-02")
        _, stats = server.dispatch("GET", "/stats")
        self.assertEqual((stats["loans"], stats["returns"]), (1, 1))

    def test_the_popular_books_are_the_most_lent_and_only_those_lent(self):
        for _ in range(3):
            models.lend(self.emma, self.ada, on="2026-12-01")
            models.give_back(self.emma, "2026-12-02")
        for _ in range(2):
            models.lend(self.kafka, self.bob, on="2026-12-01")
            models.give_back(self.kafka, "2026-12-02")
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.give_back(self.dune, "2026-12-02")
        _, stats = server.dispatch("GET", "/stats")
        self.assertEqual([(p["book_id"], p["title"], p["loans"]) for p in stats["popular"]],
                         [(self.emma, "Emma", 3), (self.kafka, "Kafka", 2), (self.dune, "Dune", 1)])

    def test_equal_popular_books_are_in_book_id_order(self):
        models.lend(self.kafka, self.ada, on="2026-12-01")
        models.lend(self.dune, self.bob, on="2026-12-01")
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            _, stats = server.dispatch("GET", "/stats")
        self.assertEqual([p["book_id"] for p in stats["popular"]], [self.dune])

    def test_the_popular_list_is_at_most_the_popular_count(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.lend(self.emma, self.bob, on="2026-12-01")
        models.lend(self.kafka, self.ada, on="2026-12-01")
        with mock.patch.object(config, "POPULAR_COUNT", 2):
            _, stats = server.dispatch("GET", "/stats")
        self.assertEqual(len(stats["popular"]), 2)


class TestHistoryCommand(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune")
        self.emma = add_book("Emma")
        self.ada = add_member("Ada")

    def test_history_prints_the_loans_latest_first(self):
        models.lend(self.dune, self.ada, on="2026-12-01")
        models.give_back(self.dune, "2026-12-05")
        models.lend(self.emma, self.ada, on="2026-12-06")
        code, lines = run_cli("history", str(self.ada))
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertRegex(lines[0], r"^2026-12-06  book %d  still out" % self.emma)
        self.assertRegex(lines[1], r"^2026-12-01  book %d  returned 2026-12-05" % self.dune)

    def test_history_of_an_unknown_member_is_refused(self):
        code, lines = run_cli("history", "99")
        self.assertEqual((code, lines), (1, ["no such member"]))

    def test_history_without_a_number_is_refused(self):
        code, lines = run_cli("history")
        self.assertEqual((code, lines), (1, ["no such member"]))

    def test_history_is_listed_in_the_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("history:") for line in lines))


class TestStatsCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_stats_prints_the_counts(self):
        dune = add_book("Dune")
        ada = add_member("Ada")
        add_member("Bob")
        models.lend(dune, ada, on="2026-12-01")
        models.give_back(dune, "2026-12-02")
        models.lend(dune, ada, on="2026-12-03")
        code, lines = run_cli("stats")
        self.assertEqual(code, 0)
        match = re.search(r"books (\d+)  members (\d+)  loans (\d+)  returns (\d+)", lines[0])
        self.assertIsNotNone(match)
        self.assertEqual(match.groups(), ("1", "2", "1", "1"))

    def test_stats_is_listed_in_the_help(self):
        code, lines = run_cli()
        self.assertTrue(any(line.strip().startswith("stats:") for line in lines))


if __name__ == "__main__":
    unittest.main()
