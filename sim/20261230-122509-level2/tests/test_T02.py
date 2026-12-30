"""Loan limit and suspended members."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


def new_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


class TestMemberFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = new_member()
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_counts_the_books_out_now(self):
        member = new_member()
        lend(new_book("One"), member)
        lend(new_book("Two"), member)
        listed = server.dispatch("GET", "/members")[1]
        self.assertEqual(listed[0]["loans"], 2)


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_default_limit_is_three(self):
        self.assertEqual(config.MAX_LOANS, 3)

    def test_a_member_can_have_max_loans_books(self):
        member = new_member()
        for i in range(config.MAX_LOANS):
            self.assertEqual(lend(new_book("B%d" % i), member)[0], 201)

    def test_a_loan_beyond_the_limit_is_409_and_nothing_is_lent(self):
        member = new_member()
        for i in range(config.MAX_LOANS):
            lend(new_book("B%d" % i), member)
        extra = new_book("Extra")
        self.assertEqual(
            lend(extra, member),
            (409, {"error": "the member has too many loans"}),
        )
        self.assertIsNone(models.find_loan(extra["id"]))

    def test_the_limit_is_read_when_used(self):
        member = new_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            lend(new_book("One"), member)
            self.assertEqual(lend(new_book("Two"), member)[0], 409)

    def test_returning_a_book_frees_a_place(self):
        member = new_member()
        books = [new_book("B%d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(books[-1], member)[0], 201)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member = new_member()
        status, answer = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], member["id"])
        self.assertIs(answer["suspended"], True)

    def test_suspended_false_ends_the_suspension(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, answer = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False}
        )
        self.assertEqual(status, 200)
        self.assertIs(answer["suspended"], False)

    def test_missing_id_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}),
        )

    def test_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}),
        )

    def test_a_suspended_member_cannot_borrow(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(
            lend(new_book(), member),
            (409, {"error": "the member is suspended"}),
        )

    def test_a_suspended_member_can_return_a_book(self):
        member = new_member()
        book = new_book()
        lend(book, member)
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_list_members_filters_suspended(self):
        ada = new_member("Ada")
        new_member("Bo")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, members = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in members], ["Ada"])

    def test_list_members_without_filter_gives_everyone(self):
        new_member("Ada")
        new_member("Bo")
        self.assertEqual(len(server.dispatch("GET", "/members")[1]), 2)


class TestSuspendCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_their_lines(self):
        member_id = new_member("Ada")["id"]
        self.assertEqual(run_cli("suspend", str(member_id)), (0, "member %d suspended\n" % member_id))
        self.assertEqual(
            run_cli("unsuspend", str(member_id)),
            (0, "member %d can borrow again\n" % member_id),
        )

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "99"), (1, "no such member\n"))
        self.assertEqual(run_cli("unsuspend", "99"), (1, "no such member\n"))

    def test_members_marks_a_suspended_member(self):
        member_id = new_member("Ada")["id"]
        new_member("Bo")
        models.set_suspended(member_id, True)
        _, text = run_cli("members")
        self.assertIn("1  Ada (suspended)\n", text)
        self.assertIn("2  Bo\n", text)
        self.assertNotIn("Bo (suspended)", text)

    def test_suspended_lists_only_suspended_members_by_id(self):
        ada_id = new_member("Ada")["id"]
        new_member("Bo")
        cy_id = new_member("Cy")["id"]
        models.set_suspended(cy_id, True)
        models.set_suspended(ada_id, True)
        code, text = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(text, "%d  Ada\n%d  Cy\n" % (ada_id, cy_id))

    def test_suspended_prints_nothing_when_none_is_suspended(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, ""))


if __name__ == "__main__":
    unittest.main()
