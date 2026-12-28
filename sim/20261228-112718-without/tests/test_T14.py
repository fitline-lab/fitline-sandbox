import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    _, data = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return data["id"]


def new_member(name="Ada"):
    _, data = server.dispatch("POST", "/members", {"name": name})
    return data["id"]


def get_log(target="/log"):
    return server.dispatch("GET", target)


def whats(entries):
    return [e["what"] for e in entries]


class TestLogEntries(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_each_of_the_four_events_is_logged(self):
        book_id = new_book("Dune")
        member_id = new_member("Ada")
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        server.dispatch("POST", "/returns", {"book_id": book_id})
        _, entries = get_log()
        self.assertEqual(
            whats(entries),
            [
                "book %d came back" % book_id,
                "lent book %d to member %d" % (book_id, member_id),
                "added member %d" % member_id,
                "added book %d" % book_id,
            ],
        )

    def test_refused_requests_are_not_logged(self):
        server.dispatch("POST", "/books", {"title": "", "author": "x"})
        server.dispatch("POST", "/members", {"name": ""})
        server.dispatch("POST", "/loans", {"book_id": 99, "member_id": 99})
        server.dispatch("POST", "/returns", {"book_id": 99})
        _, entries = get_log()
        self.assertEqual(entries, [])

    def test_a_refused_loan_of_a_book_that_is_out_is_not_logged(self):
        book_id = new_book()
        member_id = new_member()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        status, _ = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        self.assertEqual(status, 409)
        _, entries = get_log("/log?kind=loans")
        self.assertEqual(len(entries), 1)

    def test_entries_have_numbers_from_one_newest_first(self):
        new_book("A")
        new_book("B")
        _, entries = get_log()
        self.assertEqual([e["number"] for e in entries], [2, 1])
        self.assertEqual(entries[0]["what"], "added book 2")

    def test_numbers_are_not_used_twice_after_a_clear(self):
        new_book("A")
        server.dispatch("POST", "/log/clear")
        new_book("B")
        _, entries = get_log()
        self.assertEqual([e["number"] for e in entries], [2])

    def test_cli_additions_are_logged_too(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        _, entries = get_log()
        self.assertEqual(whats(entries), ["added member 1", "added book 1"])

    def test_only_the_newest_log_limit_entries_are_kept(self):
        with mock.patch.object(config, "LOG_LIMIT", 3):
            for i in range(5):
                new_book("Book %d" % i)
        _, entries = get_log()
        self.assertEqual([e["number"] for e in entries], [5, 4, 3])

    def test_the_default_limit_is_one_hundred(self):
        self.assertEqual(config.LOG_LIMIT, 100)
        for i in range(101):
            models.write_log("books", "added book %d" % (i + 1))
        self.assertEqual(len(models.LOG), 100)
        self.assertEqual(models.LOG[0].number, 2)


class TestLogRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_kind_filters_by_kind(self):
        book_id = new_book()
        member_id = new_member()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        status, books = get_log("/log?kind=books")
        self.assertEqual(status, 200)
        self.assertEqual(whats(books), ["added book %d" % book_id])
        _, members = get_log("/log?kind=members")
        self.assertEqual(whats(members), ["added member %d" % member_id])
        _, loans = get_log("/log?kind=loans")
        self.assertEqual(whats(loans), ["lent book %d to member %d" % (book_id, member_id)])

    def test_an_unknown_kind_is_400(self):
        status, data = get_log("/log?kind=cats")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "kind must be books, members or loans"})

    def test_each_entry_has_a_number_and_what(self):
        new_book()
        _, entries = get_log()
        self.assertIn("number", entries[0])
        self.assertIn("what", entries[0])

    def test_clear_answers_how_many_there_were_and_empties_the_log(self):
        new_book("A")
        new_book("B")
        status, data = server.dispatch("POST", "/log/clear")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"cleared": 2})
        _, entries = get_log()
        self.assertEqual(entries, [])

    def test_clear_on_an_empty_log_answers_zero(self):
        self.assertEqual(server.dispatch("POST", "/log/clear"), (200, {"cleared": 0}))


class TestLogCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_log_prints_newest_first(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  added member 1", "1  added book 1"])

    def test_log_with_a_kind_prints_only_that_kind(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("log", "books")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  added book 1"])

    def test_log_when_empty(self):
        code, lines = run_cli("log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["the log is empty"])

    def test_log_with_a_wrong_kind_fails(self):
        code, lines = run_cli("log", "cats")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["kind must be books, members or loans"])

    def test_clear_log_prints_the_count_and_empties_the_log(self):
        run_cli("add-book", "Dune", "Herbert")
        run_cli("add-member", "Ada")
        code, lines = run_cli("clear-log")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["cleared 2 entries"])
        self.assertEqual(run_cli("log"), (0, ["the log is empty"]))

    def test_log_and_clear_log_have_help_text(self):
        for name in ("log", "clear-log"):
            self.assertIn(name, cli.COMMANDS)
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
