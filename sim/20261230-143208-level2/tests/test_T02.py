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


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def has_line(lines, start):
    return any(line.startswith(start) for line in lines)


class TestMemberFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_new_member_is_not_suspended_and_has_no_loans(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_count_goes_up_with_each_loan(self):
        member = add_member()
        lend(add_book("A")["id"], member["id"])
        lend(add_book("B")["id"], member["id"])
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["loans"], 2)


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_cannot_have_more_than_max_loans(self):
        member = add_member()
        for i in range(config.MAX_LOANS):
            self.assertEqual(lend(add_book("B%d" % i)["id"], member["id"])[0], 201)
        extra = add_book("Extra")
        self.assertEqual(
            lend(extra["id"], member["id"]),
            (409, {"error": "the member has too many loans"}),
        )
        self.assertIsNone(models.find_loan(extra["id"]))
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_the_limit_is_read_when_used(self):
        member = add_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(lend(add_book("A")["id"], member["id"])[0], 201)
            self.assertEqual(lend(add_book("B")["id"], member["id"])[0], 409)

    def test_returning_a_book_makes_room_for_another(self):
        member = add_member()
        books = [add_book("B%d" % i) for i in range(config.MAX_LOANS)]
        for book in books:
            lend(book["id"], member["id"])
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(add_book("New")["id"], member["id"])[0], 201)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true(self):
        member = add_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)

    def test_unsuspend_with_false(self):
        member = add_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False}
        )
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_without_id_is_400(self):
        status, data = server.dispatch("POST", "/members/suspend", {})
        self.assertEqual((status, data["error"]), (400, "id is needed"))

    def test_suspend_unknown_member_is_404(self):
        status, data = server.dispatch("POST", "/members/suspend", {"id": 99})
        self.assertEqual((status, data["error"]), (404, "no such member"))

    def test_suspended_member_cannot_borrow(self):
        member = add_member()
        book = add_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(
            lend(book["id"], member["id"]),
            (409, {"error": "the member is suspended"}),
        )
        self.assertIsNone(models.find_loan(book["id"]))

    def test_suspended_member_can_return_books(self):
        member = add_member()
        book = add_book()
        lend(book["id"], member["id"])
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_unsuspended_member_can_borrow_again(self):
        member = add_member()
        book = add_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(lend(book["id"], member["id"])[0], 201)

    def test_members_filter_by_suspended(self):
        ada = add_member("Ada")
        add_member("Ben")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in data], ["Ada"])

    def test_members_without_filter_lists_everyone(self):
        add_member("Ada")
        add_member("Ben")
        _, data = server.dispatch("GET", "/members")
        self.assertEqual(len(data), 2)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_members_marks_suspended_members(self):
        ada = add_member("Ada")
        add_member("Ben")
        models.suspend(ada["id"])
        _, lines = run_cli("members")
        ada_line = [l for l in lines if l.startswith("1  Ada")][0]
        ben_line = [l for l in lines if l.startswith("2  Ben")][0]
        self.assertTrue(ada_line.endswith(" (suspended)"))
        self.assertNotIn("(suspended)", ben_line)

    def test_suspend_prints_and_returns_zero(self):
        ada = add_member("Ada")
        code, lines = run_cli("suspend", str(ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d suspended" % ada["id"]])
        self.assertTrue(models.find_member(ada["id"]).suspended)

    def test_unsuspend_prints_and_returns_zero(self):
        ada = add_member("Ada")
        models.suspend(ada["id"])
        code, lines = run_cli("unsuspend", str(ada["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d can borrow again" % ada["id"]])
        self.assertFalse(models.find_member(ada["id"]).suspended)

    def test_unknown_id_prints_no_such_member_and_returns_one(self):
        code, lines = run_cli("suspend", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])
        code, lines = run_cli("unsuspend", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_suspended_lists_suspended_members_by_id(self):
        ada = add_member("Ada")
        ben = add_member("Ben")
        add_member("Cy")
        models.suspend(ben["id"])
        models.suspend(ada["id"])
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertTrue(has_line(lines, "1  Ada"))
        self.assertTrue(has_line(lines, "2  Ben"))
        self.assertFalse(any("Cy" in l for l in lines))
        self.assertEqual([l.split()[0] for l in lines], ["1", "2"])

    def test_suspended_prints_nothing_when_none(self):
        add_member("Ada")
        code, lines = run_cli("suspended")
        self.assertEqual((code, lines), (0, []))


if __name__ == "__main__":
    unittest.main()
