"""Loan limit and suspended members."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestMemberFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = add_member()
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_counts_the_books_the_member_has_out(self):
        member = add_member()
        lend(add_book("A")["id"], member["id"])
        lend(add_book("B")["id"], member["id"])
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 2)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_is_true_by_default_and_answers_the_member(self):
        member = add_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertEqual(data["name"], "Ada")
        self.assertIs(data["suspended"], True)

    def test_false_ends_the_suspension(self):
        member = add_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_without_id_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}))

    def test_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}))

    def test_a_suspended_member_cannot_borrow(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(
            lend(book["id"], member["id"]),
            (409, {"error": "the member is suspended"}))
        self.assertEqual(models.LOANS, [])

    def test_a_suspended_member_can_return_a_book(self):
        book = add_book()
        member = add_member()
        lend(book["id"], member["id"])
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(
            server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_members_can_be_filtered_to_the_suspended(self):
        ada = add_member("Ada")
        add_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in data], ["Ada"])


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_may_have_max_loans_books(self):
        member = add_member()
        for title in ("A", "B", "C"):
            self.assertEqual(lend(add_book(title)["id"], member["id"])[0], 201)

    def test_one_more_is_409_and_nothing_is_lent(self):
        member = add_member()
        for title in ("A", "B", "C"):
            lend(add_book(title)["id"], member["id"])
        book = add_book("D")
        self.assertEqual(
            lend(book["id"], member["id"]),
            (409, {"error": "the member has too many loans"}))
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)
        self.assertIsNone(models.find_loan(book["id"]))

    def test_returning_a_book_frees_a_place(self):
        member = add_member()
        books = [add_book(t) for t in ("A", "B", "C")]
        for book in books:
            lend(book["id"], member["id"])
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(add_book("D")["id"], member["id"])[0], 201)

    def test_the_limit_is_read_when_used(self):
        member = add_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            lend(add_book("A")["id"], member["id"])
            self.assertEqual(
                lend(add_book("B")["id"], member["id"])[0], 409)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_their_lines(self):
        add_member("Ada")
        self.assertEqual(run("suspend", "1"), (0, "member 1 suspended\n"))
        self.assertEqual(run("unsuspend", "1"), (0, "member 1 can borrow again\n"))

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run("suspend", "9"), (1, "no such member\n"))
        self.assertEqual(run("unsuspend", "9"), (1, "no such member\n"))

    def test_members_marks_a_suspended_member(self):
        add_member("Ada")
        add_member("Bob")
        run("suspend", "1")
        lines = run("members")[1].splitlines()
        self.assertEqual(lines[0], "1  Ada (suspended)")
        self.assertFalse(lines[1].endswith("(suspended)"))

    def test_suspended_lists_the_suspended_by_id(self):
        add_member("Ada")
        add_member("Bob")
        add_member("Cy")
        run("suspend", "3")
        run("suspend", "1")
        lines = run("suspended")[1].splitlines()
        self.assertEqual(lines, ["1  Ada", "3  Cy"])

    def test_suspended_prints_nothing_when_none_is_suspended(self):
        add_member("Ada")
        self.assertEqual(run("suspended"), (0, ""))

    def test_the_new_commands_have_help_text(self):
        for name in ("suspend", "unsuspend", "suspended"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
