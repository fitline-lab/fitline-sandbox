import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def give_back(book):
    return server.dispatch("POST", "/returns", {"book_id": book["id"]})


def whats(kind=None):
    target = "/log" if kind is None else "/log?kind=%s" % kind
    _, data = server.dispatch("GET", target)
    return [entry["what"] for entry in data]


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_adding_a_book_is_logged_over_http(self):
        book = new_book()
        self.assertEqual(whats(), ["added book %d" % book["id"]])

    def test_adding_a_member_is_logged_over_http(self):
        member = new_member()
        self.assertEqual(whats("members"), ["added member %d" % member["id"]])

    def test_lending_and_returning_are_logged_as_loans(self):
        book = new_book()
        member = new_member()
        lend(book, member)
        give_back(book)
        self.assertEqual(whats("loans"), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
        ])

    def test_a_refused_action_is_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "x"})
        server.dispatch("POST", "/members", {})
        book = new_book()
        member = new_member()
        lend(book, member)
        self.assertEqual(lend(book, member)[0], 409)
        self.assertEqual(give_back(new_book("Emma"))[0], 404)
        self.assertEqual(len(whats()), 4)

    def test_books_added_from_the_command_line_are_logged(self):
        run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(whats("books"), ["added book 1"])

    def test_the_log_is_newest_first_with_numbers_from_one(self):
        new_book()
        new_member()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual([entry["number"] for entry in data], [2, 1])
        self.assertEqual(data[1]["what"], "added book 1")

    def test_the_kind_filter_gives_only_that_kind(self):
        new_book()
        new_member()
        self.assertEqual(whats("books"), ["added book 1"])
        self.assertEqual(whats("members"), ["added member 1"])
        self.assertEqual(whats("loans"), [])

    def test_an_unknown_kind_is_refused(self):
        self.assertEqual(server.dispatch("GET", "/log?kind=shelves"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_the_log_keeps_only_the_newest_entries(self):
        old = config.LOG_LIMIT
        self.addCleanup(setattr, config, "LOG_LIMIT", old)
        config.LOG_LIMIT = 2
        for name in ("Ada", "Bo", "Cy"):
            new_member(name)
        _, data = server.dispatch("GET", "/log")
        self.assertEqual([entry["what"] for entry in data], ["added member 3", "added member 2"])

    def test_the_limit_is_read_when_used(self):
        self.assertEqual(config.LOG_LIMIT, 100)
        old = config.LOG_LIMIT
        self.addCleanup(setattr, config, "LOG_LIMIT", old)
        config.LOG_LIMIT = 5
        for name in ("Ada", "Bo", "Cy", "Di", "Ed", "Fay"):
            new_member(name)
        self.assertEqual(len(whats()), 5)


class TestClearLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_clear_empties_the_log_and_counts_the_entries(self):
        new_book()
        new_member()
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 2}))
        self.assertEqual(whats(), [])

    def test_numbers_go_on_after_a_clear(self):
        new_book()
        server.dispatch("POST", "/log/clear")
        new_member()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(data[0]["number"], 2)
        self.assertEqual(data[0]["what"], "added member 1")

    def test_clearing_an_empty_log_counts_zero(self):
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 0}))


class TestLogCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_lists_entries_newest_first(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("2  "))
        self.assertIn("added member 1", lines[0])
        self.assertTrue(lines[1].startswith("1  "))
        self.assertIn("added book 1", lines[1])

    def test_log_with_a_kind_lists_only_that_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log", "members")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("added member 1", lines[0])

    def test_an_empty_log_says_so(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_a_wrong_kind_is_refused(self):
        code, lines = run_cli("log", "shelves")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["kind must be books, members or loans"])

    def test_clear_log_reports_and_empties(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_the_commands_have_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("log:") for line in lines))
        self.assertTrue(any(line.strip().startswith("clear-log:") for line in lines))


if __name__ == "__main__":
    unittest.main()
