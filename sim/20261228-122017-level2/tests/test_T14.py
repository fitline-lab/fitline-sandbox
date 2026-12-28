"""The library's log: what is written, GET /log, POST /log/clear, and the log commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune", author="Herbert"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def add_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def log_lines():
    """(number, what) of each entry on GET /log, newest first."""
    status, entries = server.dispatch("GET", "/log")
    assert status == 200
    return [(e["number"], e["what"]) for e in entries]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLogWrites(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_adding_a_book_and_a_member_is_logged(self):
        add_book()
        add_member()
        self.assertEqual(log_lines(), [(2, "added member 1"), (1, "added book 1")])

    def test_refused_adds_are_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "Herbert"})
        server.dispatch("POST", "/members", {"name": ""})
        self.assertEqual(log_lines(), [])

    def test_lending_and_giving_back_are_logged(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(log_lines(), [
            (4, "book 1 came back"),
            (3, "lent book 1 to member 1"),
            (2, "added member 1"),
            (1, "added book 1"),
        ])

    def test_refused_loans_and_returns_are_not_logged(self):
        book = add_book()
        server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 1})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(log_lines(), [(1, "added book 1")])

    def test_numbers_go_on_after_a_clear(self):
        add_book()
        add_book("Emma", "Austen")
        server.dispatch("POST", "/log/clear")
        add_book("Rebecca", "du Maurier")
        self.assertEqual(log_lines(), [(3, "added book 3")])

    def test_numbers_start_again_after_reset(self):
        add_book()
        models.reset()
        add_book()
        self.assertEqual(log_lines(), [(1, "added book 1")])

    def test_only_the_newest_log_limit_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for n in range(5):
                add_book("Book %d" % n, "Author")
        self.assertEqual([number for number, _ in log_lines()], [5, 4, 3])

    def test_the_default_log_limit_is_100(self):
        self.assertEqual(config.LOG_LIMIT, 100)
        for n in range(101):
            add_book("Book %d" % n, "Author")
        numbers = [number for number, _ in log_lines()]
        self.assertEqual(len(numbers), 100)
        self.assertEqual(numbers[0], 101)
        self.assertEqual(numbers[-1], 2)


class TestLogRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        add_book("Emma", "Austen")

    def test_get_log_is_newest_first_with_number_and_what(self):
        status, entries = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertEqual([e["number"] for e in entries], [5, 4, 3, 2, 1])
        self.assertEqual(entries[0]["what"], "added book 2")
        self.assertEqual(entries[1]["what"], "book 1 came back")

    def test_kind_books_members_and_loans(self):
        def whats(target):
            return [e["what"] for e in server.dispatch("GET", target)[1]]

        self.assertEqual(whats("/log?kind=books"), ["added book 2", "added book 1"])
        self.assertEqual(whats("/log?kind=members"), ["added member 1"])
        self.assertEqual(whats("/log?kind=loans"),
                         ["book 1 came back", "lent book 1 to member 1"])

    def test_another_kind_is_400(self):
        status, data = server.dispatch("GET", "/log?kind=cats")
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "kind must be books, members or loans")

    def test_clear_answers_how_many_there_were(self):
        status, data = server.dispatch("POST", "/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"cleared": 5})
        self.assertEqual(server.dispatch("GET", "/log")[1], [])

    def test_clear_on_an_empty_log_answers_zero(self):
        server.dispatch("POST", "/log/clear")
        self.assertEqual(server.dispatch("POST", "/log/clear")[1]["cleared"], 0)


class TestLogCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_lists_newest_first(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(run_cli("log"), (0, ["2  added member 1", "1  added book 1"]))

    def test_log_with_a_kind_lists_only_that_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(run_cli("log", "books"), (0, ["1  added book 1"]))

    def test_empty_log(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_wrong_kind_is_an_error(self):
        self.assertEqual(run_cli("log", "cats"),
                         (1, ["kind must be books, members or loans"]))

    def test_clear_log_empties_it(self):
        run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 1 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_new_commands_have_help_text(self):
        for name in ("log", "clear-log"):
            self.assertTrue(cli.COMMANDS[name][1])
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("log: ") for line in lines))
        self.assertTrue(any(line.strip().startswith("clear-log: ") for line in lines))


if __name__ == "__main__":
    unittest.main()
