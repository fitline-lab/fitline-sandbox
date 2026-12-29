import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def make_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book["id"]


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def whats(data):
    return [entry["what"] for entry in data]


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_four_things_are_logged_when_done(self):
        book_id = make_book()
        member_id = make_member()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        server.dispatch("POST", "/returns", {"book_id": book_id})
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(
            whats(data),
            [
                "book %d came back" % book_id,
                "lent book %d to member %d" % (book_id, member_id),
                "added member %d" % member_id,
                "added book %d" % book_id,
            ],
        )

    def test_entries_are_numbered_from_1_and_newest_first(self):
        make_book()
        make_book()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in data], [2, 1])
        self.assertEqual(data[0]["what"], "added book 2")

    def test_a_refused_thing_is_not_logged(self):
        status, _ = server.dispatch("POST", "/books", {"title": "", "author": "X"})
        self.assertEqual(status, 400)
        status, _ = server.dispatch("POST", "/members", {})
        self.assertEqual(status, 400)
        status, _ = server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 99})
        self.assertEqual(status, 404)
        status, _ = server.dispatch("POST", "/returns", {"book_id": 99})
        self.assertEqual(status, 404)
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(data, [])

    def test_a_loan_refused_for_a_book_being_out_is_not_logged(self):
        book_id = make_book()
        member_id = make_member()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        status, _ = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        self.assertEqual(status, 409)
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(len(data), 3)

    def test_only_the_newest_log_limit_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for _ in range(5):
                make_member()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in data], [5, 4, 3])

    def test_the_limit_is_read_when_used(self):
        with mock.patch.object(config, "LOG_LIMIT", 2):
            make_member()
            make_member()
            make_member()
        self.assertEqual(len(models.LOG), 2)

    def test_the_log_is_a_store_so_reset_empties_it(self):
        self.assertIn(models.LOG, models.STORES)
        make_member()
        models.reset()
        self.assertEqual(models.LOG, [])


class TestLogRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_kind_filters(self):
        book_id = make_book()
        member_id = make_member()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        server.dispatch("POST", "/returns", {"book_id": book_id})

        status, data = server.dispatch("GET", "/log?kind=books")
        self.assertEqual(status, 200)
        self.assertEqual(whats(data), ["added book %d" % book_id])

        status, data = server.dispatch("GET", "/log?kind=members")
        self.assertEqual(status, 200)
        self.assertEqual(whats(data), ["added member %d" % member_id])

        status, data = server.dispatch("GET", "/log?kind=loans")
        self.assertEqual(status, 200)
        self.assertEqual(
            whats(data),
            ["book %d came back" % book_id, "lent book %d to member %d" % (book_id, member_id)],
        )

    def test_a_wrong_kind_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/log?kind=cats"),
            (400, {"error": "kind must be books, members or loans"}),
        )

    def test_each_entry_has_a_number_and_what(self):
        make_member()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(data[0]["number"], 1)
        self.assertEqual(data[0]["what"], "added member 1")

    def test_clear_empties_the_log_and_counts_what_it_removed(self):
        make_book()
        make_member()
        status, data = server.dispatch("POST", "/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data["cleared"], 2)
        self.assertEqual(server.dispatch("GET", "/log")[1], [])

    def test_numbers_go_on_after_a_clear(self):
        make_book()
        server.dispatch("POST", "/log/clear")
        make_book()
        _, data = server.dispatch("GET", "/log")
        self.assertEqual([e["number"] for e in data], [2])

    def test_clearing_an_empty_log_says_0(self):
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 0}))


class TestLogCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_prints_newest_first(self):
        make_member("Ada")
        make_member("Bo")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("2  "))
        self.assertIn("added member 2", lines[0])
        self.assertTrue(lines[1].startswith("1  "))
        self.assertIn("added member 1", lines[1])

    def test_log_with_a_kind_prints_only_that_kind(self):
        book_id = make_book()
        make_member()
        code, lines = run_cli("log", "books")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("added book %d" % book_id, lines[0])

    def test_an_empty_log_says_so(self):
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_a_wrong_kind_prints_the_message_and_returns_1(self):
        self.assertEqual(
            run_cli("log", "cats"),
            (1, ["kind must be books, members or loans"]),
        )

    def test_clear_log_prints_the_count_and_empties_the_log(self):
        make_book()
        make_member()
        self.assertEqual(run_cli("clear-log"), (0, ["cleared 2 entries"]))
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_log_commands_have_help_text(self):
        self.assertIn("log", cli.COMMANDS)
        self.assertIn("clear-log", cli.COMMANDS)
        for name in ("log", "clear-log"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)

    def test_the_cli_and_the_http_share_the_log(self):
        run_cli("add-member", "Ada")
        _, data = server.dispatch("GET", "/log")
        self.assertEqual(whats(data), ["added member 1"])


if __name__ == "__main__":
    unittest.main()
