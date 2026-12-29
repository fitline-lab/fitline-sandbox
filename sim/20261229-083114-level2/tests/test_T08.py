import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def lend(book_id, member_id, on):
    return server.dispatch("POST", "/loans",
                           {"book_id": book_id, "member_id": member_id, "on": on})


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


class TestReturnDay(unittest.TestCase):
    def setUp(self):
        models.reset()
        server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        server.dispatch("POST", "/members", {"name": "Ada"})

    def test_return_on_a_given_day_is_recorded(self):
        lend(1, 1, "2026-12-01")
        self.assertEqual(give_back(1, "2026-12-05")[0], 200)
        status, data = server.dispatch("GET", "/history")
        self.assertEqual(data[0]["returned"], "2026-12-05")

    def test_return_without_on_is_today(self):
        lend(1, 1, "2026-12-01")
        give_back(1)
        self.assertEqual(server.dispatch("GET", "/history")[1][0]["returned"],
                         models.date.today().isoformat())

    def test_bad_on_is_400_and_book_stays_lent(self):
        lend(1, 1, "2026-12-01")
        for bad in ("2026-13-01", "yesterday", 20261201, ""):
            self.assertEqual(give_back(1, bad),
                             (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(len(models.LOANS), 1)
        self.assertIsNone(server.dispatch("GET", "/history")[1][0]["returned"])

    def test_return_of_book_not_out_is_still_404(self):
        self.assertEqual(give_back(1, "2026-12-05"),
                         (404, {"error": "the book is not out"}))


class TestHistoryRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        for title in ("Dune", "Emma"):
            server.dispatch("POST", "/books", {"title": title, "author": "A"})
        for name in ("Ada", "Grace"):
            server.dispatch("POST", "/members", {"name": name})
        lend(1, 1, "2026-12-01")
        give_back(1, "2026-12-03")
        lend(2, 2, "2026-12-04")
        lend(1, 2, "2026-12-10")

    def test_latest_first_with_null_while_out(self):
        status, data = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        self.assertEqual([(e["book_id"], e["member_id"]) for e in data],
                         [(1, 2), (2, 2), (1, 1)])
        self.assertEqual(data[0]["lent"], "2026-12-10")
        self.assertIsNone(data[0]["returned"])
        self.assertEqual(data[2]["returned"], "2026-12-03")
        for entry in data:
            self.assertTrue({"book_id", "member_id", "lent", "returned"} <= set(entry))

    def test_filter_by_member_and_book(self):
        self.assertEqual([e["book_id"] for e in server.dispatch(
            "GET", "/history?member_id=2")[1]], [1, 2])
        self.assertEqual([e["member_id"] for e in server.dispatch(
            "GET", "/history?book_id=1")[1]], [2, 1])
        self.assertEqual([e["book_id"] for e in server.dispatch(
            "GET", "/history?book_id=1&member_id=1")[1]], [1])

    def test_bad_filter_is_400(self):
        status, data = server.dispatch("GET", "/history?member_id=x")
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_at_most_history_limit_entries_the_latest(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            data = server.dispatch("GET", "/history")[1]
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["lent"], "2026-12-10")

    def test_history_survives_return_and_relend(self):
        give_back(1, "2026-12-11")
        lend(1, 1, "2026-12-12")
        data = server.dispatch("GET", "/history?book_id=1")[1]
        self.assertEqual([(e["member_id"], e["returned"]) for e in data],
                         [(1, None), (2, "2026-12-11"), (1, "2026-12-03")])


class TestStatsRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        for title in ("Dune", "Emma", "Ulysses"):
            server.dispatch("POST", "/books", {"title": title, "author": "A"})
        for name in ("Ada", "Grace"):
            server.dispatch("POST", "/members", {"name": name})

    def test_counts_with_nothing_lent(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]),
                         (3, 2, 0, 0))
        self.assertEqual(data["popular"], [])

    def test_counts_and_popular_order(self):
        lend(2, 1, "2026-12-01")
        give_back(2, "2026-12-02")
        lend(2, 2, "2026-12-03")
        give_back(2, "2026-12-04")
        lend(1, 1, "2026-12-05")
        lend(3, 2, "2026-12-06")
        give_back(3, "2026-12-07")
        lend(3, 1, "2026-12-08")
        data = server.dispatch("GET", "/stats")[1]
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]),
                         (3, 2, 2, 3))
        self.assertEqual(data["popular"], [
            {"book_id": 2, "title": "Emma", "loans": 2},
            {"book_id": 3, "title": "Ulysses", "loans": 2},
            {"book_id": 1, "title": "Dune", "loans": 1},
        ])

    def test_popular_is_limited_to_popular_count(self):
        lend(1, 1, "2026-12-01")
        lend(2, 1, "2026-12-01")
        lend(3, 2, "2026-12-01")
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            data = server.dispatch("GET", "/stats")[1]
        self.assertEqual(data["popular"], [{"book_id": 1, "title": "Dune", "loans": 1}])


class TestHistoryCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        server.dispatch("POST", "/members", {"name": "Ada"})
        lend(1, 1, "2026-12-01")
        give_back(1, "2026-12-03")
        lend(2, 1, "2026-12-04")

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_history_lines_latest_first(self):
        code, lines = self.run_cli("history", "1")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2026-12-04  book 2  still out",
            "2026-12-01  book 1  returned 2026-12-03",
        ])

    def test_history_unknown_member(self):
        code, lines = self.run_cli("history", "9")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_history_without_member_is_usage(self):
        code, lines = self.run_cli("history")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["usage: history MEMBER_ID"])

    def test_stats_line(self):
        code, lines = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 2  members 1  loans 1  returns 1", lines)

    def test_help_lists_new_commands(self):
        code, lines = self.run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("history: ", text)
        self.assertIn("stats: ", text)


if __name__ == "__main__":
    unittest.main()
