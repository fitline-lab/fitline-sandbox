import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def add_member(name):
    return server.dispatch("POST", "/members", {"name": name})[1]


class TestLog(unittest.TestCase):
    def setUp(self):
        models.reset()

    def set_setting(self, name, value):
        old = getattr(config, name)
        setattr(config, name, value)
        self.addCleanup(setattr, config, name, old)

    def whats(self, target="/log"):
        status, entries = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return [e["what"] for e in entries]

    # What gets logged

    def test_each_done_action_is_logged_over_http(self):
        book = add_book("Dune", "Herbert")
        member = add_member("Ada")
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(self.whats(), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
            "added member %d" % member["id"],
            "added book %d" % book["id"],
        ])

    def test_refused_actions_are_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "Herbert"})
        server.dispatch("POST", "/members", {})
        book = add_book("Dune", "Herbert")
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 99})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(self.whats(), ["added book %d" % book["id"]])

    def test_a_loan_refused_for_a_book_out_is_not_logged_twice(self):
        book = add_book("Dune", "Herbert")
        member = add_member("Ada")
        ids = {"book_id": book["id"], "member_id": member["id"]}
        server.dispatch("POST", "/loans", ids)
        server.dispatch("POST", "/loans", ids)
        self.assertEqual(len(self.whats("/log?kind=loans")), 1)

    def test_the_command_line_logs_too(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        run_cli("add-book", "", "Herbert")  # refused, not logged
        self.assertEqual(self.whats(), ["added member 1", "added book 1"])

    # GET /log

    def test_entries_are_numbered_from_one_newest_first(self):
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in entries], [2, 1])
        self.assertEqual(entries[0]["what"], "added book 2")

    def test_numbers_are_not_used_twice_after_clear(self):
        add_book("Dune", "Herbert")
        server.dispatch("POST", "/log/clear")
        add_book("Emma", "Austen")
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in entries], [2])

    def test_kind_filters_the_entries(self):
        book = add_book("Dune", "Herbert")
        member = add_member("Ada")
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(self.whats("/log?kind=books"), ["added book %d" % book["id"]])
        self.assertEqual(self.whats("/log?kind=members"), ["added member %d" % member["id"]])
        self.assertEqual(self.whats("/log?kind=loans"), [
            "book %d came back" % book["id"],
            "lent book %d to member %d" % (book["id"], member["id"]),
        ])

    def test_a_wrong_kind_is_400(self):
        self.assertEqual(server.dispatch("GET", "/log?kind=cats"),
                         (400, {"error": "kind must be books, members or loans"}))

    def test_only_the_newest_log_limit_entries_are_kept(self):
        self.set_setting("LOG_LIMIT", 3)
        for n in range(5):
            add_member("m%d" % n)
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in entries], [5, 4, 3])

    def test_the_default_limit_is_100(self):
        self.assertEqual(config.LOG_LIMIT, 100)
        for n in range(101):
            add_member("m%d" % n)
        _, entries = server.dispatch("GET", "/log")
        self.assertEqual(len(entries), 100)
        self.assertEqual(entries[0]["number"], 101)
        self.assertEqual(entries[-1]["number"], 2)

    # POST /log/clear

    def test_clear_empties_the_log_and_says_how_many(self):
        add_member("Ada")
        add_member("Bo")
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 2}))
        self.assertEqual(self.whats(), [])
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 0}))

    # The command line

    def test_log_prints_number_and_text_newest_first(self):
        run_cli("add-member", "Ada")
        run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(run_cli("log"), (0, ["2  added book 1", "1  added member 1"]))

    def test_log_with_a_kind(self):
        run_cli("add-member", "Ada")
        run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(run_cli("log", "members"), (0, ["1  added member 1"]))

    def test_an_empty_log_says_so(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_a_wrong_kind_on_the_command_line_is_refused(self):
        self.assertEqual(run_cli("log", "cats"),
                         (1, ["kind must be books, members or loans"]))

    def test_clear_log_prints_the_count_and_empties(self):
        run_cli("add-member", "Ada")
        run_cli("add-member", "Bo")
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_log_commands_have_help_text(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("log [books|members|loans]", text)
        self.assertIn("clear-log", text)


if __name__ == "__main__":
    unittest.main()
