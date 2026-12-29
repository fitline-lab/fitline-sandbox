import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanLimitAndSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Book"):
        return server.dispatch("POST", "/books", {"title": title, "author": "Someone"})[1]

    def add_member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def lend(self, book, member):
        return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})

    def suspend(self, member, suspended=None):
        body = {"id": member["id"]}
        if suspended is not None:
            body["suspended"] = suspended
        return server.dispatch("POST", "/members/suspend", body)

    # Data and the member object

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = self.add_member()
        self.assertFalse(member["suspended"])
        self.assertEqual(member["loans"], 0)
        _, members = server.dispatch("GET", "/members")
        self.assertFalse(members[0]["suspended"])
        self.assertEqual(members[0]["loans"], 0)

    def test_loans_count_follows_lending_and_returning(self):
        member = self.add_member()
        book = self.add_book()
        self.lend(book, member)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 0)

    # Loan limit

    def test_a_member_cannot_have_more_than_max_loans(self):
        member = self.add_member()
        books = [self.add_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            self.assertEqual(self.lend(book, member)[0], 201)
        status, data = self.lend(books[-1], member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member has too many loans")
        self.assertIsNone(models.find_loan(books[-1]["id"]))
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_the_limit_is_read_when_used(self):
        member = self.add_member()
        first, second = self.add_book("One"), self.add_book("Two")
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(self.lend(first, member)[0], 201)
            self.assertEqual(self.lend(second, member)[1]["error"], "the member has too many loans")

    def test_the_limit_is_per_member(self):
        ada, ben = self.add_member("Ada"), self.add_member("Ben")
        for i in range(config.MAX_LOANS):
            self.assertEqual(self.lend(self.add_book("A%d" % i), ada)[0], 201)
        self.assertEqual(self.lend(self.add_book("B"), ben)[0], 201)

    def test_returning_a_book_frees_a_place(self):
        member = self.add_member()
        books = [self.add_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            self.lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(self.lend(books[-1], member)[0], 201)

    # Suspension

    def test_suspend_sets_the_flag_and_answers_the_member(self):
        member = self.add_member()
        status, data = self.suspend(member)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertTrue(data["suspended"])
        self.assertTrue(models.find_member(member["id"]).suspended)

    def test_suspend_false_ends_the_suspension(self):
        member = self.add_member()
        self.suspend(member)
        status, data = self.suspend(member, suspended=False)
        self.assertEqual(status, 200)
        self.assertFalse(data["suspended"])
        self.assertEqual(self.lend(self.add_book(), member)[0], 201)

    def test_a_suspended_member_cannot_borrow(self):
        member = self.add_member()
        self.suspend(member)
        status, data = self.lend(self.add_book(), member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member is suspended")
        self.assertEqual(models.LOANS, [])

    def test_a_suspended_member_can_return_books(self):
        member = self.add_member()
        book = self.add_book()
        self.lend(book, member)
        self.suspend(member)
        status, _ = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)

    def test_suspend_without_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}), (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}),
        )

    def test_get_members_can_filter_suspended(self):
        ada = self.add_member("Ada")
        self.add_member("Ben")
        cy = self.add_member("Cy")
        self.suspend(ada)
        self.suspend(cy)
        _, members = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual([m["id"] for m in members], [ada["id"], cy["id"]])
        self.assertTrue(all(m["suspended"] for m in members))

    # Command line

    def test_members_line_marks_a_suspended_member(self):
        ada = self.add_member("Ada")
        ben = self.add_member("Ben")
        self.suspend(ada)
        _, lines = run_cli("members")
        ada_line = [l for l in lines if l.startswith("%d  Ada" % ada["id"])]
        ben_line = [l for l in lines if l.startswith("%d  Ben" % ben["id"])]
        self.assertEqual(len(ada_line), 1)
        self.assertTrue(ada_line[0].endswith(" (suspended)"))
        self.assertEqual(len(ben_line), 1)
        self.assertFalse(ben_line[0].endswith(" (suspended)"))

    def test_suspend_command_prints_and_returns_0(self):
        self.add_member("Ada")
        self.assertEqual(run_cli("suspend", "1"), (0, ["member 1 suspended"]))
        self.assertTrue(models.find_member(1).suspended)

    def test_unsuspend_command_prints_and_returns_0(self):
        self.add_member("Ada")
        run_cli("suspend", "1")
        self.assertEqual(run_cli("unsuspend", "1"), (0, ["member 1 can borrow again"]))
        self.assertFalse(models.find_member(1).suspended)

    def test_suspend_unknown_id_returns_1(self):
        self.assertEqual(run_cli("suspend", "7"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "7"), (1, ["no such member"]))

    def test_suspended_command_lists_suspended_members_by_id(self):
        self.add_member("Ada")
        self.add_member("Ben")
        self.add_member("Cy")
        run_cli("suspend", "3")
        run_cli("suspend", "1")
        _, lines = run_cli("suspended")
        self.assertEqual(lines, ["1  Ada", "3  Cy"])

    def test_suspended_command_prints_nothing_when_none(self):
        self.add_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_each_new_command_has_help(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
