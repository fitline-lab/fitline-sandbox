import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def what_of(entries):
    return [e["what"] for e in entries]


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_each_done_change_is_logged_with_its_kind(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        _, log = server.dispatch("GET", "/log")
        self.assertEqual(what_of(log), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
            "added member %d" % member["id"],
            "added book %d" % book["id"],
        ])

    def test_numbers_start_at_1_and_go_up(self):
        add_book()
        add_member()
        _, log = server.dispatch("GET", "/log")
        self.assertEqual(sorted(e["number"] for e in log), [1, 2])

    def test_refused_changes_are_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "Herbert"})
        server.dispatch("POST", "/members", {"name": ""})
        book = add_book()
        server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 1})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        _, log = server.dispatch("GET", "/log")
        self.assertEqual(what_of(log), ["added book %d" % book["id"]])

    def test_a_refused_cli_add_is_not_logged(self):
        run_cli("add-book", "Dune")
        self.assertEqual(models.log_entries(), [])

    def test_log_limit_keeps_only_the_newest_entries(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for i in range(5):
                add_member("m%d" % i)
        _, log = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in log], [5, 4, 3])

    def test_numbers_go_on_after_clear(self):
        add_member()
        server.dispatch("POST", "/log/clear")
        add_member()
        _, log = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in log], [2])


class TestLogHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_get_log_is_newest_first(self):
        add_book("A", "X")
        add_member("Ada")
        status, log = server.dispatch("GET", "/log")
        self.assertEqual(status, 200)
        self.assertGreater(log[0]["number"], log[1]["number"])
        self.assertEqual(what_of(log), ["added member 1", "added book 1"])

    def test_kind_filters(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        _, books = server.dispatch("GET", "/log?kind=books")
        _, members = server.dispatch("GET", "/log?kind=members")
        _, loans = server.dispatch("GET", "/log?kind=loans")
        self.assertEqual(what_of(books), ["added book 1"])
        self.assertEqual(what_of(members), ["added member 1"])
        self.assertEqual(what_of(loans), ["lent book 1 to member 1"])

    def test_bad_kind_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/log?kind=cars"),
            (400, {"error": "kind must be books, members or loans"}),
        )

    def test_clear_empties_and_counts(self):
        add_book()
        add_member()
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 2}))
        self.assertEqual(server.dispatch("GET", "/log")[1], [])
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 0}))

    def test_entries_have_number_and_what(self):
        add_book()
        _, log = server.dispatch("GET", "/log")
        self.assertEqual(log[0]["number"], 1)
        self.assertEqual(log[0]["what"], "added book 1")


class TestLogCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_lists_newest_first(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  added member 1", "1  added book 1"])

    def test_log_with_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(run_cli("log", "books")[1], ["1  added book 1"])
        self.assertEqual(run_cli("log", "loans")[1], ["the log is empty"])

    def test_empty_log(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_bad_kind_is_refused(self):
        self.assertEqual(run_cli("log", "cars"), (1, ["kind must be books, members or loans"]))

    def test_clear_log(self):
        run_cli("add-member", "Ada")
        run_cli("add-member", "Bo")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_log_commands_have_help(self):
        for name in ("log", "clear-log"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
