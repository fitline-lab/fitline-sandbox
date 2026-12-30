"""The library's log (T14)."""

import io
import unittest

from shelf import cli, config, models, server


def whats(entries):
    """The what of each entry, from the HTTP dicts or from models.LogEntry objects."""
    return [e["what"] if isinstance(e, dict) else e.what for e in entries]


class TestT14(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.limit = config.LOG_LIMIT
        self.addCleanup(setattr, config, "LOG_LIMIT", self.limit)
        self.dune = models.add_book("Dune", "Herbert")
        self.ada = models.add_member("Ada")

    def get(self, target):
        return server.dispatch("GET", target)

    def post(self, target, body=None):
        return server.dispatch("POST", target, body)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    # Which actions are logged

    def test_each_kind_of_action_is_logged_when_done(self):
        models.add_book("Emma", "Austen")
        models.lend(self.dune.id, self.ada.id)
        models.give_back(self.dune.id)
        self.assertEqual(
            [(e.kind, e.what) for e in models.log_entries()],
            [
                ("loans", "book 1 came back"),
                ("loans", "lent book 1 to member 1"),
                ("books", "added book 2"),
                ("members", "added member 1"),
                ("books", "added book 1"),
            ],
        )

    def test_refused_actions_are_not_logged(self):
        before = len(models.log_entries())
        self.post("/books", {"title": "", "author": "Nobody"})
        self.post("/members", {"name": ""})
        self.post("/loans", {"book_id": 1, "member_id": 99})
        self.post("/loans", {"book_id": 1, "member_id": 1})
        self.post("/loans", {"book_id": 1, "member_id": 1})
        self.post("/returns", {"book_id": 1})
        self.post("/returns", {"book_id": 1})
        self.assertEqual(len(models.log_entries()), before + 2)
        self.assertEqual(
            whats(models.log_entries()),
            ["book 1 came back", "lent book 1 to member 1", "added member 1", "added book 1"],
        )

    def test_a_command_line_add_is_logged(self):
        self.run_cli("add-member", "Bo")
        self.assertEqual(
            whats(models.log_entries()), ["added member 2", "added member 1", "added book 1"]
        )

    def test_a_refused_command_line_add_is_not_logged(self):
        code, _ = self.run_cli("add-book", "", "Nobody")
        self.assertEqual(code, 1)
        self.assertEqual(whats(models.log_entries()), ["added member 1", "added book 1"])

    # HTTP: GET /log

    def test_get_log_is_newest_first_with_number_and_what(self):
        status, entries = self.get("/log")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(e["number"], e["what"]) for e in entries],
            [(2, "added member 1"), (1, "added book 1")],
        )

    def test_get_log_of_one_kind(self):
        models.lend(self.dune.id, self.ada.id)
        models.give_back(self.dune.id)
        self.assertEqual(
            whats(self.get("/log?kind=books")[1]), ["added book 1"]
        )
        self.assertEqual(
            whats(self.get("/log?kind=members")[1]), ["added member 1"]
        )
        self.assertEqual(
            whats(self.get("/log?kind=loans")[1]),
            ["book 1 came back", "lent book 1 to member 1"],
        )

    def test_get_log_with_a_bad_kind_is_400(self):
        self.assertEqual(
            self.get("/log?kind=books2"),
            (400, {"error": "kind must be books, members or loans"}),
        )

    def test_get_log_when_empty_is_an_empty_list(self):
        models.reset()
        self.assertEqual(self.get("/log"), (200, []))

    # HTTP: POST /log/clear

    def test_clear_empties_the_log_and_says_how_many_there_were(self):
        self.assertEqual(self.post("/log/clear"), (200, {"cleared": 2}))
        self.assertEqual(self.get("/log"), (200, []))

    def test_numbers_go_on_after_a_clear(self):
        self.post("/log/clear")
        models.add_book("Emma", "Austen")
        status, entries = self.get("/log")
        self.assertEqual(status, 200)
        self.assertEqual([(e["number"], e["what"]) for e in entries], [(3, "added book 2")])

    # The limit

    def test_only_the_newest_log_limit_entries_are_kept(self):
        config.LOG_LIMIT = 3
        for title in ["A", "B", "C", "D"]:
            models.add_book(title, "Someone")
        status, entries = self.get("/log")
        self.assertEqual([e["number"] for e in entries], [6, 5, 4])
        self.assertEqual(whats(entries), ["added book 5", "added book 4", "added book 3"])

    # Command line

    def test_log_prints_number_and_what_newest_first(self):
        code, lines = self.run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  added member 1", "1  added book 1"])

    def test_log_with_a_kind_prints_only_that_kind(self):
        self.assertEqual(self.run_cli("log", "books"), (0, ["1  added book 1"]))

    def test_log_when_empty_says_so(self):
        models.reset()
        self.assertEqual(self.run_cli("log"), (0, ["the log is empty"]))

    def test_log_with_a_bad_kind_is_an_error(self):
        self.assertEqual(
            self.run_cli("log", "pens"),
            (1, ["kind must be books, members or loans"]),
        )

    def test_clear_log_prints_how_many_and_empties_the_log(self):
        self.assertEqual(self.run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(self.run_cli("log"), (0, ["the log is empty"]))

    def test_every_new_command_has_a_help_text(self):
        for name in ["log", "clear-log"]:
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
