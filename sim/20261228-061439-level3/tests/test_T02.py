import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_books(count):
    return [server.dispatch("POST", "/books", {"title": "Book %d" % i, "author": "A"})[1]
            for i in range(count)]


def add_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_limit_is_a_setting(self):
        self.assertEqual(config.MAX_LOANS, 3)

    def test_a_member_may_have_max_loans_books(self):
        member = add_member()
        for book in add_books(config.MAX_LOANS):
            self.assertEqual(lend(book, member)[0], 201)

    def test_a_loan_past_the_limit_is_refused(self):
        member = add_member()
        books = add_books(config.MAX_LOANS + 1)
        for book in books[:config.MAX_LOANS]:
            lend(book, member)
        status, data = lend(books[-1], member)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(books[-1]["id"]))

    def test_the_limit_is_read_when_used(self):
        member = add_member()
        books = add_books(2)
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(lend(books[0], member)[0], 201)
            self.assertEqual(lend(books[1], member)[1], {"error": "the member has too many loans"})

    def test_returning_a_book_frees_a_place(self):
        member = add_member()
        books = add_books(config.MAX_LOANS + 1)
        for book in books[:config.MAX_LOANS]:
            lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(books[-1], member)[0], 201)

    def test_member_json_shows_loans_and_suspension(self):
        member = add_member()
        book = add_books(1)[0]
        lend(book, member)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["id"], member["id"])
        self.assertEqual(listed[0]["loans"], 1)
        self.assertIs(listed[0]["suspended"], False)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended(self):
        _, data = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertIs(data["suspended"], False)
        self.assertEqual(data["loans"], 0)

    def test_suspend_defaults_to_true(self):
        member = add_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)

    def test_suspended_false_ends_the_suspension(self):
        member = add_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_without_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}),
                         (400, {"error": "id is needed"}))

    def test_suspend_an_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}),
                         (404, {"error": "no such member"}))

    def test_a_suspended_member_cannot_borrow(self):
        member = add_member()
        book = add_books(1)[0]
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(lend(book, member),
                         (409, {"error": "the member is suspended"}))
        self.assertIsNone(models.find_loan(book["id"]))

    def test_a_suspended_member_can_return_a_book(self):
        member = add_member()
        book = add_books(1)[0]
        lend(book, member)
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_members_can_be_filtered_by_suspension(self):
        ada = add_member("Ada")
        bob = add_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [bob["id"]])
        _, everyone = server.dispatch("GET", "/members")
        self.assertEqual([m["id"] for m in everyone], [ada["id"], bob["id"]])


class TestSuspensionCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_a_line(self):
        add_member("Ada")
        self.assertEqual(run_cli("suspend", "1"), (0, "member 1 suspended\n"))
        self.assertEqual(run_cli("unsuspend", "1"), (0, "member 1 can borrow again\n"))

    def test_an_unknown_id_prints_no_such_member(self):
        code, out = run_cli("suspend", "7")
        self.assertEqual(code, 1)
        self.assertIn("no such member", out)
        code, out = run_cli("unsuspend", "7")
        self.assertEqual(code, 1)
        self.assertIn("no such member", out)

    def test_members_marks_a_suspended_member(self):
        add_member("Ada")
        run_cli("suspend", "1")
        _, out = run_cli("members")
        self.assertIn("1  Ada (suspended)", out.splitlines())

    def test_members_does_not_mark_an_active_member(self):
        add_member("Ada")
        _, out = run_cli("members")
        self.assertIn("1  Ada", out.splitlines())
        self.assertNotIn("(suspended)", out)

    def test_suspended_lists_the_suspended_members_by_id(self):
        add_member("Ada")
        add_member("Bob")
        add_member("Cy")
        run_cli("suspend", "3")
        run_cli("suspend", "1")
        _, out = run_cli("suspended")
        self.assertEqual(out.splitlines(), ["1  Ada", "3  Cy"])

    def test_suspended_prints_nothing_when_none_is_suspended(self):
        add_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, ""))

    def test_the_new_commands_have_help(self):
        _, out = run_cli()
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn("  %s: " % name, out)


if __name__ == "__main__":
    unittest.main()
