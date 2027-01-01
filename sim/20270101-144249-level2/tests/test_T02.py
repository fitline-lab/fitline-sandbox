import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def lend(self, book, member):
        return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})

    def test_a_member_may_have_max_loans_books(self):
        member = new_member()
        for _ in range(config.MAX_LOANS):
            self.assertEqual(self.lend(new_book(), member)[0], 201)
        status, data = self.lend(new_book(), member)
        self.assertEqual((status, data["error"]), (409, "the member has too many loans"))

    def test_the_limit_is_read_when_used(self):
        member = new_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(self.lend(new_book(), member)[0], 201)
            self.assertEqual(self.lend(new_book(), member)[0], 409)

    def test_a_refused_loan_lends_nothing(self):
        member = new_member()
        for _ in range(config.MAX_LOANS):
            self.lend(new_book(), member)
        self.lend(new_book(), member)
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_returning_a_book_frees_a_place(self):
        member = new_member()
        books = [new_book() for _ in range(config.MAX_LOANS)]
        for book in books:
            self.lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(self.lend(new_book(), member)[0], 201)

    def test_member_has_suspended_and_loans_fields(self):
        member = new_member()
        self.assertFalse(member["suspended"])
        self.assertEqual(member["loans"], 0)
        self.lend(new_book(), member)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["loans"], 1)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true(self):
        member = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertTrue(data["suspended"])

    def test_suspend_false_lifts_the_suspension(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertFalse(data["suspended"])

    def test_suspend_needs_an_id(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}),
                         (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}),
                         (404, {"error": "no such member"}))

    def test_suspended_member_cannot_borrow(self):
        member, book = new_member(), new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual((status, data["error"]), (409, "the member is suspended"))
        self.assertEqual(models.LOANS, [])

    def test_suspended_member_can_return_a_book(self):
        member, book = new_member(), new_book()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_unsuspended_member_can_borrow_again(self):
        member, book = new_member(), new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})[0], 201)

    def test_get_members_filters_suspended(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [bob["id"]])


class TestSuspendCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_their_lines(self):
        member = new_member()
        self.assertEqual(run_cli("suspend", str(member["id"]))[1], ["member %d suspended" % member["id"]])
        self.assertEqual(run_cli("unsuspend", str(member["id"]))[1], ["member %d can borrow again" % member["id"]])

    def test_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "99"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "99"), (1, ["no such member"]))

    def test_members_marks_suspended_members(self):
        ada = new_member("Ada")
        new_member("Bob")
        run_cli("suspend", str(ada["id"]))
        _, lines = run_cli("members")
        self.assertIn("1  Ada (suspended)", lines)
        bob = [line for line in lines if line.startswith("2  Bob")]
        self.assertEqual(len(bob), 1)
        self.assertNotIn("(suspended)", bob[0])

    def test_suspended_lists_suspended_members_by_id(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        run_cli("suspend", str(bob["id"]))
        run_cli("suspend", str(ada["id"]))
        _, lines = run_cli("suspended")
        self.assertEqual(lines, ["1  Ada", "2  Bob"])

    def test_suspended_prints_nothing_when_none(self):
        new_member()
        self.assertEqual(run_cli("suspended"), (0, []))


if __name__ == "__main__":
    unittest.main()
