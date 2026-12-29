"""The library's log."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def get_log(query=""):
    status, data = server.dispatch("GET", "/log" + query)
    return status, data


def whats(query=""):
    status, data = get_log(query)
    assert status == 200, data
    return [e["what"] for e in data]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_four_things_are_logged(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(whats(), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
            "added member %d" % member["id"],
            "added book %d" % book["id"],
        ])

    def test_a_refused_thing_is_not_logged(self):
        status, _ = server.dispatch("POST", "/books", {"title": "", "author": "X"})
        self.assertEqual(status, 400)
        server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 99})
        server.dispatch("POST", "/returns", {"book_id": 99})
        self.assertEqual(whats(), [])

    def test_a_refused_loan_is_not_logged(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        status, _ = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(status, 409)
        self.assertEqual(len(whats()), 3)

    def test_numbers_start_at_1_and_go_up(self):
        add_book("A")
        add_book("B")
        status, data = get_log()
        self.assertEqual(status, 200)
        self.assertEqual([e["number"] for e in data], [2, 1])

    def test_the_newest_come_first(self):
        add_book("A")
        add_member("Ada")
        self.assertEqual(whats(), ["added member 1", "added book 1"])

    def test_the_cli_logs_too(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(whats(), ["added member 1", "added book 1"])

    def test_a_refused_cli_add_is_not_logged(self):
        code, _ = run_cli("add-book", "", "Herbert")
        self.assertEqual(code, 1)
        self.assertEqual(whats(), [])


class TestLogKinds(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = add_book()
        self.member = add_member()
        server.dispatch("POST", "/loans", {"book_id": self.book["id"], "member_id": self.member["id"]})

    def test_books_only(self):
        self.assertEqual(whats("?kind=books"), ["added book %d" % self.book["id"]])

    def test_members_only(self):
        self.assertEqual(whats("?kind=members"), ["added member %d" % self.member["id"]])

    def test_loans_are_lent_and_came_back(self):
        server.dispatch("POST", "/returns", {"book_id": self.book["id"]})
        self.assertEqual(whats("?kind=loans"), [
            "book %d came back" % self.book["id"],
            "lent book %d to member %d" % (self.book["id"], self.member["id"]),
        ])

    def test_a_bad_kind_is_400(self):
        status, data = get_log("?kind=films")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "kind must be books, members or loans"})


class TestLogClear(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_clear_empties_and_says_how_many(self):
        add_book("A")
        add_book("B")
        status, data = server.dispatch("POST", "/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data["cleared"], 2)
        self.assertEqual(whats(), [])

    def test_numbers_go_on_after_a_clear(self):
        add_book("A")
        server.dispatch("POST", "/log/clear")
        add_book("B")
        _, data = get_log()
        self.assertEqual([e["number"] for e in data], [2])


class TestLogLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_limit_is_in_config(self):
        self.assertEqual(config.LOG_LIMIT, 100)

    def test_only_the_newest_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for i in range(5):
                add_book(str(i))
        _, data = get_log()
        self.assertEqual([e["number"] for e in data], [5, 4, 3])

    def test_the_limit_is_read_when_used(self):
        for i in range(3):
            add_book(str(i))
        with mock.patch.object(config, "LOG_LIMIT", 1):
            add_book("last")
        _, data = get_log()
        self.assertEqual([e["number"] for e in data], [4])


class TestLogCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_an_empty_log(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_the_log_lines_are_number_two_spaces_what(self):
        run_cli("add-book", "Dune", "Herbert")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  added book 1"])

    def test_log_with_a_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(run_cli("log", "members")[1], ["2  added member 1"])
        self.assertEqual(run_cli("log", "loans")[1], ["the log is empty"])

    def test_a_wrong_kind_is_refused(self):
        self.assertEqual(run_cli("log", "films"),
                         (1, ["kind must be books, members or loans"]))

    def test_clear_log(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-book", "Emma", "Austen")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_the_commands_have_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.lstrip().startswith("log:") for line in lines))
        self.assertTrue(any(line.lstrip().startswith("clear-log:") for line in lines))


if __name__ == "__main__":
    unittest.main()
