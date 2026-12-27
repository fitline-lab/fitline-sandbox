import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def make_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def make_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_cannot_have_more_than_max_loans(self):
        member = make_member()
        for i in range(config.MAX_LOANS):
            self.assertEqual(lend(make_book("B%d" % i), member)[0], 201)
        extra = make_book("Extra")
        status, data = lend(extra, member)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(extra["id"]))

    def test_the_limit_is_read_when_used(self):
        member = make_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(lend(make_book("One"), member)[0], 201)
            self.assertEqual(lend(make_book("Two"), member)[0], 409)

    def test_returning_a_book_frees_a_place(self):
        member = make_member()
        books = [make_book("B%d" % i) for i in range(config.MAX_LOANS)]
        for book in books:
            lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(make_book("New"), member)[0], 201)

    def test_loans_are_counted_per_member(self):
        ada, bob = make_member("Ada"), make_member("Bob")
        for i in range(config.MAX_LOANS):
            lend(make_book("B%d" % i), ada)
        self.assertEqual(lend(make_book("Bob's"), bob)[0], 201)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = make_member()
        self.assertFalse(member["suspended"])
        self.assertEqual(member["loans"], 0)

    def test_the_loans_count_shows_on_the_member(self):
        member = make_member()
        lend(make_book(), member)
        listed = server.dispatch("GET", "/members")[1]
        self.assertEqual(listed[0]["loans"], 1)

    def test_suspend_defaults_to_true(self):
        member = make_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertTrue(data["suspended"])

    def test_suspend_false_ends_the_suspension(self):
        member = make_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertFalse(data["suspended"])

    def test_suspend_without_id_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}))

    def test_a_suspended_member_cannot_borrow(self):
        member, book = make_member(), make_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = lend(book, member)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})
        self.assertIsNone(models.find_loan(book["id"]))

    def test_a_suspended_member_can_return_a_book(self):
        member, book = make_member(), make_book()
        lend(book, member)
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_the_member_can_borrow_again_after_unsuspend(self):
        member, book = make_member(), make_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(lend(book, member)[0], 201)

    def test_members_can_be_filtered_by_suspended(self):
        ada, bob = make_member("Ada"), make_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [bob["id"]])

    def test_the_unfiltered_members_list_has_everyone(self):
        make_member("Ada")
        bob = make_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        ids = [m["id"] for m in server.dispatch("GET", "/members")[1]]
        self.assertEqual(len(ids), 2)


class TestSuspensionCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_a_line(self):
        member = make_member()
        code, lines = run_cli("suspend", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d suspended" % member["id"]])
        self.assertTrue(models.find_member(member["id"]).suspended)

    def test_unsuspend_prints_a_line(self):
        member = make_member()
        run_cli("suspend", str(member["id"]))
        code, lines = run_cli("unsuspend", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d can borrow again" % member["id"]])
        self.assertFalse(models.find_member(member["id"]).suspended)

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "99"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "99"), (1, ["no such member"]))

    def test_suspended_lists_suspended_members_by_id(self):
        ada, bob, cy = make_member("Ada"), make_member("Bob"), make_member("Cy")
        run_cli("suspend", str(cy["id"]))
        run_cli("suspend", str(ada["id"]))
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ada" % ada["id"], "%d  Cy" % cy["id"]])

    def test_suspended_prints_nothing_when_none_is_suspended(self):
        make_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_members_marks_a_suspended_member(self):
        ada, bob = make_member("Ada"), make_member("Bob")
        run_cli("suspend", str(ada["id"]))
        _, lines = run_cli("members")
        self.assertTrue(lines[0].endswith(" (suspended)"))
        self.assertIn("Ada", lines[0])
        self.assertNotIn("(suspended)", lines[1])

    def test_each_new_command_has_help(self):
        for name in ("suspend", "unsuspend", "suspended"):
            _, help_text = cli.COMMANDS[name]
            self.assertTrue(help_text)


if __name__ == "__main__":
    unittest.main()
