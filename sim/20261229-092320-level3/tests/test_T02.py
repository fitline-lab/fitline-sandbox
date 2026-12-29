import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book["id"]


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_may_have_max_loans_books(self):
        member = add_member()
        for _ in range(config.MAX_LOANS):
            book = add_book()
            self.assertEqual(server.dispatch("POST", "/loans", {"book_id": book, "member_id": member})[0], 201)

    def test_one_more_loan_is_refused_and_nothing_is_lent(self):
        member = add_member()
        for _ in range(config.MAX_LOANS):
            server.dispatch("POST", "/loans", {"book_id": add_book(), "member_id": member})
        extra = add_book()
        self.assertEqual(
            server.dispatch("POST", "/loans", {"book_id": extra, "member_id": member}),
            (409, {"error": "the member has too many loans"}),
        )
        self.assertIsNone(models.find_loan(extra))

    def test_the_limit_is_read_from_config(self):
        member = add_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            server.dispatch("POST", "/loans", {"book_id": add_book(), "member_id": member})
            status, data = server.dispatch("POST", "/loans", {"book_id": add_book(), "member_id": member})
        self.assertEqual((status, data["error"]), (409, "the member has too many loans"))

    def test_a_returned_book_frees_a_place(self):
        member = add_member()
        books = [add_book() for _ in range(config.MAX_LOANS)]
        for book in books:
            server.dispatch("POST", "/loans", {"book_id": book, "member_id": member})
        server.dispatch("POST", "/returns", {"book_id": books[0]})
        self.assertEqual(server.dispatch("POST", "/loans", {"book_id": add_book(), "member_id": member})[0], 201)

    def test_member_object_shows_loans_count(self):
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": add_book(), "member_id": member})
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)
        self.assertIs(members[0]["suspended"], False)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_new_member_is_not_suspended(self):
        add_member()
        _, members = server.dispatch("GET", "/members")
        self.assertIs(members[0]["suspended"], False)
        self.assertEqual(members[0]["loans"], 0)

    def test_suspend_defaults_to_true(self):
        member = add_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], True)
        self.assertEqual(data["id"], member)

    def test_suspend_false_ends_suspension(self):
        member = add_member()
        server.dispatch("POST", "/members/suspend", {"id": member})
        status, data = server.dispatch("POST", "/members/suspend", {"id": member, "suspended": False})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_without_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}), (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}), (404, {"error": "no such member"}))

    def test_suspended_member_cannot_borrow(self):
        member = add_member()
        book = add_book()
        server.dispatch("POST", "/members/suspend", {"id": member})
        self.assertEqual(
            server.dispatch("POST", "/loans", {"book_id": book, "member_id": member}),
            (409, {"error": "the member is suspended"}),
        )
        self.assertIsNone(models.find_loan(book))

    def test_suspended_member_can_return_books(self):
        member = add_member()
        book = add_book()
        server.dispatch("POST", "/loans", {"book_id": book, "member_id": member})
        server.dispatch("POST", "/members/suspend", {"id": member})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book})[0], 200)

    def test_members_filter_by_suspended(self):
        ada = add_member("Ada")
        add_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada})
        _, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual([m["id"] for m in data], [ada])
        _, everyone = server.dispatch("GET", "/members")
        self.assertEqual(len(everyone), 2)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_messages(self):
        member = add_member()
        self.assertEqual(run_cli("suspend", str(member)), (0, "member %d suspended\n" % member))
        self.assertEqual(run_cli("unsuspend", str(member)), (0, "member %d can borrow again\n" % member))

    def test_unknown_member_prints_no_such_member(self):
        self.assertEqual(run_cli("suspend", "99"), (1, "no such member\n"))
        self.assertEqual(run_cli("unsuspend", "99"), (1, "no such member\n"))

    def test_members_marks_suspended_line(self):
        ada = add_member("Ada")
        add_member("Bob")
        run_cli("suspend", str(ada))
        _, text = run_cli("members")
        lines = text.splitlines()
        self.assertEqual(lines[0], "1  Ada (suspended)")
        self.assertEqual(lines[1], "2  Bob")

    def test_suspended_lists_suspended_members(self):
        ada = add_member("Ada")
        add_member("Bob")
        cara = add_member("Cara")
        run_cli("suspend", str(ada))
        run_cli("suspend", str(cara))
        self.assertEqual(run_cli("suspended"), (0, "1  Ada\n3  Cara\n"))

    def test_suspended_prints_nothing_when_none(self):
        add_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, ""))

    def test_commands_have_help_text(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
