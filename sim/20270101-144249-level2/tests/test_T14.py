import io
import unittest

from shelf import cli, config, models, server


def run_cli(*args):
    out = io.StringIO()
    code = cli.main(list(args), out)
    return code, out.getvalue().splitlines()


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.ann = server.dispatch("POST", "/members", {"name": "Ann"})

    def whats(self, target="/log"):
        status, entries = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return [e["what"] for e in entries]

    def test_done_actions_are_logged_newest_first(self):
        # setUp added two books and a member
        self.assertEqual(self.whats(), [
            "added member %d" % self.ann["id"],
            "added book %d" % self.emma["id"],
            "added book %d" % self.dune["id"],
        ])

    def test_lend_and_return_are_logged(self):
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ann["id"]})
        server.dispatch("POST", "/returns", {"book_id": self.dune["id"]})
        self.assertEqual(self.whats("/log?kind=loans"), [
            "book %d came back" % self.dune["id"],
            "lent book %d to member %d" % (self.dune["id"], self.ann["id"]),
        ])

    def test_refused_actions_are_not_logged(self):
        before = self.whats()
        server.dispatch("POST", "/books", {"title": "", "author": "x"})
        server.dispatch("POST", "/members", {})
        server.dispatch("POST", "/loans", {"book_id": 99, "member_id": self.ann["id"]})
        server.dispatch("POST", "/returns", {"book_id": self.dune["id"]})
        self.assertEqual(self.whats(), before)

    def test_entries_have_numbers_from_one_and_never_repeat(self):
        server.dispatch("POST", "/members", {"name": "Bo"})
        _, entries = server.dispatch("GET", "/log")
        numbers = [e["number"] for e in entries]
        self.assertEqual(sorted(numbers, reverse=True), numbers)
        self.assertEqual(len(set(numbers)), len(numbers))
        self.assertEqual(min(numbers), 1)

    def test_kind_filter(self):
        self.assertEqual(self.whats("/log?kind=members"),
                         ["added member %d" % self.ann["id"]])
        self.assertEqual(len(self.whats("/log?kind=books")), 2)
        self.assertEqual(self.whats("/log?kind=loans"), [])

    def test_unknown_kind_is_400(self):
        self.assertEqual(server.dispatch("GET", "/log?kind=cars"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_clear_empties_and_numbers_go_on(self):
        status, data = server.dispatch("POST", "/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data["cleared"], 3)
        self.assertEqual(self.whats(), [])
        server.dispatch("POST", "/members", {"name": "Cy"})
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(entries[0]["number"], 4)

    def test_only_the_newest_log_limit_entries_are_kept(self):
        old = config.LOG_LIMIT
        config.LOG_LIMIT = 2
        try:
            server.dispatch("POST", "/members", {"name": "Bo"})
            server.dispatch("POST", "/members", {"name": "Cy"})
            _, entries = server.dispatch("GET", "/log")
            self.assertEqual([e["number"] for e in entries], [5, 4])
        finally:
            config.LOG_LIMIT = old

    def test_log_limit_zero_keeps_nothing(self):
        old = config.LOG_LIMIT
        config.LOG_LIMIT = 0
        try:
            server.dispatch("POST", "/members", {"name": "Bo"})
            self.assertEqual(self.whats(), [])
        finally:
            config.LOG_LIMIT = old

    def test_the_log_is_a_store(self):
        self.assertIn(models.LOG, models.STORES)


class TestLogCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_actions_from_the_command_line_are_logged(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ann")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  added member 1", "1  added book 1"])

    def test_log_prints_number_two_spaces_and_what(self):
        run_cli("add-member", "Ann")
        _, lines = run_cli("log")
        self.assertEqual(lines, ["1  added member 1"])

    def test_log_with_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ann")
        _, lines = run_cli("log", "books")
        self.assertEqual(lines, ["1  added book 1"])

    def test_empty_log(self):
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["the log is empty"])

    def test_wrong_kind(self):
        code, lines = run_cli("log", "cars")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["kind must be books, members or loans"])

    def test_clear_log(self):
        run_cli("add-member", "Ann")
        run_cli("add-member", "Bo")
        code, lines = run_cli("clear-log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["cleared 2 entries"])
        self.assertEqual(run_cli("log")[1], ["the log is empty"])

    def test_commands_have_help_text(self):
        for name in ("log", "clear-log"):
            self.assertTrue(cli.COMMANDS[name][1])

    def test_refused_command_is_not_logged(self):
        run_cli("add-book", "", "")
        self.assertEqual(run_cli("log")[1], ["the log is empty"])
