import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run(*argv):
    """Run one command. Return (exit code, output lines)."""
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanLimitAndSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def new_member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def new_book(self, title="Dune"):
        return server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})[1]

    def lend(self, book, member):
        return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})

    def test_new_member_is_not_suspended_and_has_no_loans(self):
        member = self.new_member()
        self.assertFalse(member["suspended"])
        self.assertEqual(member["loans"], 0)

    def test_member_loans_count_goes_up_with_each_loan(self):
        ada = self.new_member()
        self.lend(self.new_book("A"), ada)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual([m["loans"] for m in listed if m["id"] == ada["id"]], [1])

    def test_a_member_cannot_have_more_than_max_loans(self):
        ada = self.new_member()
        books = [self.new_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            self.assertEqual(self.lend(book, ada)[0], 201)
        status, data = self.lend(books[-1], ada)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member has too many loans")
        self.assertIsNone(models.find_loan(books[-1]["id"]))
        self.assertEqual(models.count_loans(ada["id"]), config.MAX_LOANS)

    def test_the_loan_limit_is_read_when_used(self):
        ada = self.new_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(self.lend(self.new_book("A"), ada)[0], 201)
            status, data = self.lend(self.new_book("B"), ada)
        self.assertEqual((status, data["error"]), (409, "the member has too many loans"))

    def test_returning_a_book_frees_a_loan_slot(self):
        ada = self.new_member()
        books = [self.new_book("Book %d" % i) for i in range(config.MAX_LOANS)]
        for book in books:
            self.lend(book, ada)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(self.lend(self.new_book("Extra"), ada)[0], 201)

    def test_suspend_defaults_to_true(self):
        ada = self.new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], ada["id"])
        self.assertTrue(data["suspended"])

    def test_a_suspended_member_cannot_borrow(self):
        ada = self.new_member()
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = self.lend(self.new_book(), ada)
        self.assertEqual((status, data["error"]), (409, "the member is suspended"))

    def test_a_suspended_member_can_return_a_book(self):
        ada = self.new_member()
        book = self.new_book()
        self.assertEqual(self.lend(book, ada)[0], 201)
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_unsuspend_lets_the_member_borrow_again(self):
        ada = self.new_member()
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": ada["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertFalse(data["suspended"])
        self.assertEqual(self.lend(self.new_book(), ada)[0], 201)

    def test_suspend_without_an_id_is_400(self):
        status, data = server.dispatch("POST", "/members/suspend", {})
        self.assertEqual((status, data["error"]), (400, "id is needed"))

    def test_suspend_an_unknown_member_is_404(self):
        status, data = server.dispatch("POST", "/members/suspend", {"id": 99})
        self.assertEqual((status, data["error"]), (404, "no such member"))

    def test_list_only_the_suspended_members(self):
        ada = self.new_member("Ada")
        bob = self.new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        _, everyone = server.dispatch("GET", "/members")
        self.assertEqual(len(everyone), 2)
        status, listed = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in listed], [bob["id"]])
        self.assertNotIn(ada["id"], [m["id"] for m in listed])


class TestSuspensionCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_the_member(self):
        models.add_member("Ada")
        self.assertEqual(run("suspend", "1"), (0, ["member 1 suspended"]))
        self.assertTrue(models.find_member(1).suspended)

    def test_unsuspend_prints_the_member(self):
        models.add_member("Ada")
        models.set_suspended(models.find_member(1), True)
        self.assertEqual(run("unsuspend", "1"), (0, ["member 1 can borrow again"]))
        self.assertFalse(models.find_member(1).suspended)

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run("suspend", "99"), (1, ["no such member"]))
        self.assertEqual(run("unsuspend", "99"), (1, ["no such member"]))

    def test_members_marks_a_suspended_member(self):
        models.add_member("Ada")
        models.set_suspended(models.find_member(1), True)
        _, lines = run("members")
        self.assertIn("1  Ada (suspended)", lines)

    def test_suspended_lists_the_suspended_members_by_id(self):
        models.add_member("Ada")
        models.add_member("Bob")
        models.add_member("Cy")
        models.set_suspended(models.find_member(3), True)
        models.set_suspended(models.find_member(1), True)
        self.assertEqual(run("suspended"), (0, ["1  Ada", "3  Cy"]))

    def test_suspended_prints_nothing_when_nobody_is_suspended(self):
        models.add_member("Ada")
        self.assertEqual(run("suspended"), (0, []))

    def test_each_new_command_has_a_help_text(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
