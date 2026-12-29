"""Loan limit and suspended members."""

import io
import unittest

from shelf import cli, config, models, server


def make_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestMemberFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = make_member()
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_counts_the_books_the_member_has(self):
        member = make_member()
        lend(make_book("A"), member)
        lend(make_book("B"), member)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["loans"], 2)

    def test_the_loan_limit_is_in_config(self):
        self.assertEqual(config.MAX_LOANS, 3)


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_can_have_max_loans_books(self):
        member = make_member()
        for i in range(config.MAX_LOANS):
            self.assertEqual(lend(make_book(str(i)), member)[0], 201)

    def test_one_more_book_is_refused_with_409(self):
        member = make_member()
        for i in range(config.MAX_LOANS):
            lend(make_book(str(i)), member)
        extra = make_book("extra")
        status, data = lend(extra, member)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(extra["id"]))

    def test_the_limit_is_read_when_used(self):
        member = make_member()
        old = config.MAX_LOANS
        self.addCleanup(setattr, config, "MAX_LOANS", old)
        config.MAX_LOANS = 1
        lend(make_book("A"), member)
        self.assertEqual(lend(make_book("B"), member)[0], 409)

    def test_returning_a_book_makes_room(self):
        member = make_member()
        books = [make_book(str(i)) for i in range(config.MAX_LOANS)]
        for book in books:
            lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(make_book("new"), member)[0], 201)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member = make_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)
        self.assertTrue(models.find_member(member["id"]).suspended)

    def test_suspended_false_ends_the_suspension(self):
        member = make_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_without_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}),
                         (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}),
                         (404, {"error": "no such member"}))

    def test_a_suspended_member_cannot_borrow(self):
        member = make_member()
        book = make_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(lend(book, member), (409, {"error": "the member is suspended"}))
        self.assertIsNone(models.find_loan(book["id"]))

    def test_a_suspended_member_can_return_a_book(self):
        member = make_member()
        book = make_book()
        lend(book, member)
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_unsuspended_member_can_borrow_again(self):
        member = make_member()
        book = make_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(lend(book, member)[0], 201)

    def test_members_filter_by_suspended(self):
        ada = make_member("Ada")
        make_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, listed = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in listed], ["Ada"])
        self.assertIs(listed[0]["suspended"], True)

    def test_members_without_filter_lists_everyone(self):
        make_member("Ada")
        make_member("Bob")
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(len(listed), 2)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_and_returns_0(self):
        make_member("Ada")
        self.assertEqual(run_cli("suspend", "1"), (0, ["member 1 suspended"]))
        self.assertTrue(models.find_member(1).suspended)

    def test_unsuspend_prints_and_returns_0(self):
        make_member("Ada")
        run_cli("suspend", "1")
        self.assertEqual(run_cli("unsuspend", "1"), (0, ["member 1 can borrow again"]))
        self.assertFalse(models.find_member(1).suspended)

    def test_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "7"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "7"), (1, ["no such member"]))

    def test_members_marks_a_suspended_member(self):
        make_member("Ada")
        make_member("Bob")
        run_cli("suspend", "1")
        _, lines = run_cli("members")
        self.assertIn("1  Ada (suspended)", lines)
        self.assertIn("2  Bob", lines)

    def test_suspended_lists_only_suspended_members_by_id(self):
        make_member("Ada")
        make_member("Bob")
        make_member("Cy")
        run_cli("suspend", "3")
        run_cli("suspend", "1")
        self.assertEqual(run_cli("suspended"), (0, ["1  Ada", "3  Cy"]))

    def test_suspended_prints_nothing_when_none(self):
        make_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_each_new_command_has_help(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
