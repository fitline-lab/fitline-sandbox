import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "X"})
    return book["id"]


def add_member(name="Ada"):
    _, person = server.dispatch("POST", "/members", {"name": name})
    return person["id"]


def lend(book_id, member_id):
    status, loan = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
    assert status == 201, loan
    return loan


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def whats(entries):
    return [e["what"] for e in entries]


class TestLogWrites(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_each_of_the_four_things_is_logged_when_done(self):
        book = add_book()
        member = add_member()
        lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": book})
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(whats(entries), [
            "book %d came back" % book,
            "lent book %d to member %d" % (book, member),
            "added member %d" % member,
            "added book %d" % book,
        ])

    def test_a_refused_thing_is_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "X"})
        server.dispatch("POST", "/members", {"name": ""})
        book = add_book()
        lend(book, add_member())
        status, _ = server.dispatch("POST", "/loans", {"book_id": book, "member_id": 1})
        self.assertEqual(status, 409)
        server.dispatch("POST", "/returns", {"book_id": 99})
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(whats(entries), [
            "lent book 1 to member 1",
            "added member 1",
            "added book 1",
        ])

    def test_the_command_line_logs_too(self):
        run_cli("add-book", "Emma", "Austen")
        run_cli("add-member", "Ada")
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(whats(entries), ["added member 1", "added book 1"])

    def test_numbers_start_at_one_and_go_up_by_one(self):
        add_book()
        add_book()
        add_member()
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in entries], [3, 2, 1])

    def test_numbers_are_not_reused_after_a_clear(self):
        add_book()
        server.dispatch("POST", "/log/clear")
        add_book()
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(entries[0]["number"], 2)

    def test_only_the_newest_log_limit_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for _ in range(5):
                add_member()
            _, entries = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in entries], [5, 4, 3])


class TestLogRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_entries_have_a_number_and_what_newest_first(self):
        add_book()
        status, entries = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertEqual(entries[0]["what"], "added book 1")
        self.assertEqual(entries[0]["number"], 1)

    def test_an_empty_log_is_an_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/log"), (200, []))

    def test_kind_keeps_only_that_kind(self):
        book = add_book()
        member = add_member()
        lend(book, member)
        _, books = server.dispatch("GET", "/log?kind=books")
        self.assertEqual(whats(books), ["added book %d" % book])
        _, members = server.dispatch("GET", "/log?kind=members")
        self.assertEqual(whats(members), ["added member %d" % member])
        _, loans = server.dispatch("GET", "/log?kind=loans")
        self.assertEqual(whats(loans), ["lent book %d to member %d" % (book, member)])

    def test_another_kind_is_400(self):
        self.assertEqual(server.dispatch("GET", "/log?kind=cats"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_clear_empties_the_log_and_counts_what_there_was(self):
        add_book()
        add_member()
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 2}))
        self.assertEqual(server.dispatch("GET", "/log"), (200, []))
        self.assertEqual(server.dispatch("POST", "/log/clear")[1]["cleared"], 0)


class TestLogCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_prints_newest_first(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertIn("2  added member 1", lines)
        self.assertIn("1  added book 1", lines)
        self.assertEqual(lines.index("2  added member 1"), 0)

    def test_log_with_a_kind_prints_only_that_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log", "members")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith("added member 1"))

    def test_an_empty_log_says_so(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_a_wrong_kind_is_refused(self):
        self.assertEqual(run_cli("log", "cats"),
                         (1, ["kind must be books, members or loans"]))

    def test_clear_log_empties_and_reports_the_count(self):
        run_cli("add-member", "Ada")
        run_cli("add-member", "Bo")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_log_commands_have_help(self):
        self.assertIn("log", cli.COMMANDS)
        self.assertIn("clear-log", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["log"][1])
        self.assertTrue(cli.COMMANDS["clear-log"][1])


if __name__ == "__main__":
    unittest.main()
