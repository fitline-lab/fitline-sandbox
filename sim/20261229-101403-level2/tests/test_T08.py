"""Loan history and statistics: POST /returns "on", GET /history, GET /stats, and the CLI."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def post(target, body):
    status, data = server.dispatch("POST", target, body)
    assert status in (200, 201), (status, data)
    return data


def make_books_and_members():
    for title in ("Dune", "Emma", "Zen", "Ulysses"):
        post("/books", {"title": title, "author": "Someone"})
    for name in ("Ada", "Bo"):
        post("/members", {"name": name})


class HistorySetup(unittest.TestCase):
    def setUp(self):
        models.reset()
        make_books_and_members()


class TestReturnOn(HistorySetup):
    def test_return_with_on_sets_the_day(self):
        post("/loans", {"book_id": 1, "member_id": 1, "on": "2026-12-01"})
        status, data = server.dispatch("POST", "/returns",
                                       {"book_id": 1, "on": "2026-12-05"})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], 1)
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], "2026-12-05")

    def test_return_without_on_is_today(self):
        post("/loans", {"book_id": 1, "member_id": 1})
        server.dispatch("POST", "/returns", {"book_id": 1})
        _, history = server.dispatch("GET", "/history")
        self.assertEqual(history[0]["returned"], models.today().isoformat())

    def test_bad_on_is_400_and_the_book_stays_lent(self):
        post("/loans", {"book_id": 1, "member_id": 1, "on": "2026-12-01"})
        status, data = server.dispatch("POST", "/returns",
                                       {"book_id": 1, "on": "2026-02-30"})
        self.assertEqual((status, data),
                         (400, {"error": "on must be a date, YYYY-MM-DD"}))
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual([(l["book_id"], l["member_id"]) for l in loans], [(1, 1)])

    def test_return_of_a_book_not_out_is_still_404(self):
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": 2}),
                         (404, {"error": "the book is not out"}))


class TestHistory(HistorySetup):
    def setUp(self):
        super().setUp()
        # Loans made in this order: book 1 to Ada, book 2 to Bo, book 3 to Ada.
        post("/loans", {"book_id": 1, "member_id": 1, "on": "2026-12-01"})
        post("/loans", {"book_id": 2, "member_id": 2, "on": "2026-12-02"})
        post("/loans", {"book_id": 3, "member_id": 1, "on": "2026-12-03"})
        post("/returns", {"book_id": 1, "on": "2026-12-10"})

    def test_latest_first_with_returned_or_null(self):
        status, data = server.dispatch("GET", "/history")
        self.assertEqual(status, 200)
        rows = [(e["book_id"], e["member_id"], e["lent"], e["returned"]) for e in data]
        self.assertEqual(rows, [
            (3, 1, "2026-12-03", None),
            (2, 2, "2026-12-02", None),
            (1, 1, "2026-12-01", "2026-12-10"),
        ])

    def test_member_filter(self):
        _, data = server.dispatch("GET", "/history?member_id=1")
        self.assertEqual([e["book_id"] for e in data], [3, 1])

    def test_book_filter(self):
        _, data = server.dispatch("GET", "/history?book_id=2")
        self.assertEqual([e["member_id"] for e in data], [2])

    def test_filters_combine(self):
        _, data = server.dispatch("GET", "/history?member_id=2&book_id=1")
        self.assertEqual(data, [])

    def test_bad_filter_is_400(self):
        status, _ = server.dispatch("GET", "/history?member_id=ada")
        self.assertEqual(status, 400)

    def test_at_most_history_limit_latest(self):
        with mock.patch.object(config, "HISTORY_LIMIT", 2):
            _, data = server.dispatch("GET", "/history")
        self.assertEqual([e["book_id"] for e in data], [3, 2])

    def test_history_limit_is_read_when_used(self):
        self.assertEqual(config.HISTORY_LIMIT, 50)
        _, data = server.dispatch("GET", "/history")
        self.assertEqual(len(data), 3)


class TestStats(HistorySetup):
    def setUp(self):
        super().setUp()
        # Book 1 lent 3 times, books 2 and 3 lent 2 times each, book 4 never.
        for book_id, member_id, day in [
            (1, 1, "2026-12-01"), (2, 1, "2026-12-02"), (1, 2, "2026-12-03"),
            (3, 2, "2026-12-04"), (3, 1, "2026-12-05"), (1, 1, "2026-12-06"),
            (2, 2, "2026-12-07"),
        ]:
            post("/loans", {"book_id": book_id, "member_id": member_id, "on": day})
            server.dispatch("POST", "/returns", {"book_id": book_id, "on": day})

    def test_counts(self):
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual(data["books"], 4)
        self.assertEqual(data["members"], 2)
        self.assertEqual(data["loans"], 0)
        self.assertEqual(data["returns"], 7)

    def test_loans_is_books_out_now(self):
        post("/loans", {"book_id": 4, "member_id": 1})
        _, data = server.dispatch("GET", "/stats")
        self.assertEqual(data["loans"], 1)
        self.assertEqual(data["returns"], 7)

    def test_popular_most_first_ties_by_book_id_and_only_lent_books(self):
        _, data = server.dispatch("GET", "/stats")
        self.assertEqual([(p["book_id"], p["title"], p["loans"]) for p in data["popular"]],
                         [(1, "Dune", 3), (2, "Emma", 2), (3, "Zen", 2)])

    def test_popular_count_is_read_when_used(self):
        with mock.patch.object(config, "POPULAR_COUNT", 1):
            _, data = server.dispatch("GET", "/stats")
        self.assertEqual([p["book_id"] for p in data["popular"]], [1])

    def test_no_loans_gives_empty_popular(self):
        models.reset()
        make_books_and_members()
        _, data = server.dispatch("GET", "/stats")
        self.assertEqual(data["popular"], [])
        self.assertEqual((data["books"], data["members"], data["loans"], data["returns"]),
                         (4, 2, 0, 0))


class TestCommands(HistorySetup):
    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_history_lines_latest_first(self):
        post("/loans", {"book_id": 1, "member_id": 1, "on": "2026-12-01"})
        post("/loans", {"book_id": 2, "member_id": 1, "on": "2026-12-02"})
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-12-09"})
        code, lines = self.run_cli("history", "1")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2026-12-02  book 2  still out",
            "2026-12-01  book 1  returned 2026-12-09",
        ])

    def test_history_unknown_member(self):
        code, lines = self.run_cli("history", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_history_needs_a_member(self):
        code, _ = self.run_cli("history")
        self.assertEqual(code, 2)

    def test_stats_line(self):
        post("/loans", {"book_id": 1, "member_id": 1, "on": "2026-12-01"})
        server.dispatch("POST", "/returns", {"book_id": 1, "on": "2026-12-02"})
        post("/loans", {"book_id": 2, "member_id": 2, "on": "2026-12-03"})
        code, lines = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("books 4  members 2  loans 1  returns 1", lines)

    def test_commands_have_help_text(self):
        for name in ("history", "stats"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
