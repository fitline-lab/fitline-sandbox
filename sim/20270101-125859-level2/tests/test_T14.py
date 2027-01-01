"""The library's log."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def post(path, body=None):
    return server.dispatch("POST", path, body)


def whats(query=""):
    status, data = server.dispatch("GET", "/log" + query)
    assert status == 200, data
    return [e["what"] for e in data]


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_four_events_are_logged_over_http(self):
        _, book = post("/books", {"title": "Dune", "author": "Herbert"})
        _, member = post("/members", {"name": "Ada"})
        post("/loans", {"book_id": book["id"], "member_id": member["id"]})
        post("/returns", {"book_id": book["id"]})
        self.assertEqual(whats(), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
            "added member %d" % member["id"],
            "added book %d" % book["id"],
        ])

    def test_the_command_line_logs_too(self):
        run("add-book", "Dune", "Herbert")
        run("add-member", "Ada", "Lovelace")
        self.assertEqual(whats(), ["added member 1", "added book 1"])

    def test_a_refused_request_is_not_logged(self):
        post("/books", {"title": "", "author": "x"})
        post("/members", {"name": ""})
        post("/loans", {"book_id": 9, "member_id": 9})
        post("/returns", {"book_id": 9})
        run("add-book", "", "x")
        self.assertEqual(whats(), [])

    def test_a_loan_of_a_book_that_is_out_is_not_logged_twice(self):
        _, book = post("/books", {"title": "Dune", "author": "Herbert"})
        _, first = post("/members", {"name": "Ada"})
        _, second = post("/members", {"name": "Bob"})
        post("/loans", {"book_id": book["id"], "member_id": first["id"]})
        status, _ = post("/loans", {"book_id": book["id"], "member_id": second["id"]})
        self.assertEqual(status, 409)
        lent = [w for w in whats() if w.startswith("lent")]
        self.assertEqual(len(lent), 1)

    def test_numbers_start_at_1_and_go_up_by_one(self):
        post("/members", {"name": "Ada"})
        post("/members", {"name": "Bob"})
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(data, [
            {"number": 2, "what": "added member 2"},
            {"number": 1, "what": "added member 1"},
        ])

    def test_the_newest_come_first(self):
        post("/members", {"name": "Ada"})
        post("/members", {"name": "Bob"})
        self.assertEqual(whats(), ["added member 2", "added member 1"])


class TestLogFilter(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, book = post("/books", {"title": "Dune", "author": "Herbert"})
        _, member = post("/members", {"name": "Ada"})
        post("/loans", {"book_id": book["id"], "member_id": member["id"]})
        post("/returns", {"book_id": book["id"]})

    def test_kind_books(self):
        self.assertEqual(whats("?kind=books"), ["added book 1"])

    def test_kind_members(self):
        self.assertEqual(whats("?kind=members"), ["added member 1"])

    def test_kind_loans_has_lent_and_came_back(self):
        self.assertEqual(whats("?kind=loans"),
                         ["book 1 came back", "lent book 1 to member 1"])

    def test_another_kind_is_400(self):
        self.assertEqual(server.dispatch("GET", "/log?kind=books2"),
                         (400, {"error": "kind must be books, members or loans"}))


class TestClearLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_clear_answers_how_many_there_were_and_empties_the_log(self):
        post("/members", {"name": "Ada"})
        post("/members", {"name": "Bob"})
        status, data = post("/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data["cleared"], 2)
        self.assertEqual(whats(), [])

    def test_numbers_go_on_after_a_clear(self):
        post("/members", {"name": "Ada"})
        post("/log/clear")
        post("/members", {"name": "Bob"})
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(data, [{"number": 2, "what": "added member 2"}])


class TestLogLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_only_the_newest_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 2):
            for name in ("A", "B", "C"):
                post("/members", {"name": name})
            _, data = server.dispatch("GET", "/log")
        self.assertEqual(data, [
            {"number": 3, "what": "added member 3"},
            {"number": 2, "what": "added member 2"},
        ])

    def test_the_default_limit_is_100(self):
        self.assertEqual(config.LOG_LIMIT, 100)
        for i in range(101):
            post("/members", {"name": "M%d" % i})
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(len(data), 100)
        self.assertEqual(data[0]["number"], 101)
        self.assertEqual(data[-1]["number"], 2)


class TestLogCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_an_empty_log_says_so(self):
        self.assertEqual(run("log"), (0, "the log is empty\n"))

    def test_log_prints_number_two_spaces_and_what_newest_first(self):
        run("add-member", "Ada")
        run("add-book", "Dune", "Herbert")
        self.assertEqual(run("log"),
                         (0, "2  added book 1\n1  added member 1\n"))

    def test_log_with_a_kind(self):
        run("add-member", "Ada")
        run("add-book", "Dune", "Herbert")
        self.assertEqual(run("log", "members"), (0, "1  added member 1\n"))

    def test_a_wrong_kind_is_an_error(self):
        self.assertEqual(run("log", "nope"),
                         (1, "kind must be books, members or loans\n"))

    def test_clear_log_prints_the_count_and_empties(self):
        run("add-member", "Ada")
        run("add-member", "Bob")
        self.assertEqual(run("clear-log"), (0, "cleared 2 entries\n"))
        self.assertEqual(run("log"), (0, "the log is empty\n"))

    def test_the_new_commands_have_help_text(self):
        for name in ("log", "clear-log"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
