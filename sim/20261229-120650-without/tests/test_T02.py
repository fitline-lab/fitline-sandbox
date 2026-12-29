import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def make_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book["id"]


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member_id = make_member()
        _, members = server.dispatch("GET", "/members")
        mine = [m for m in members if m["id"] == member_id][0]
        self.assertIs(mine["suspended"], False)
        self.assertEqual(mine["loans"], 0)

    def test_a_member_cannot_have_more_than_max_loans(self):
        member_id = make_member()
        for _ in range(config.MAX_LOANS):
            book_id = make_book()
            self.assertEqual(
                server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})[0],
                201,
            )
        extra = make_book("Extra")
        status, data = server.dispatch("POST", "/loans", {"book_id": extra, "member_id": member_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(extra))
        _, member = server.dispatch("GET", "/members")
        self.assertEqual(member[0]["loans"], config.MAX_LOANS)

    def test_returning_a_book_frees_a_place(self):
        member_id = make_member()
        books = [make_book() for _ in range(config.MAX_LOANS + 1)]
        for book_id in books[:config.MAX_LOANS]:
            server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        server.dispatch("POST", "/returns", {"book_id": books[0]})
        status, _ = server.dispatch("POST", "/loans", {"book_id": books[-1], "member_id": member_id})
        self.assertEqual(status, 201)

    def test_the_limit_is_read_when_used(self):
        member_id = make_member()
        first, second = make_book(), make_book()
        with mock.patch.object(config, "MAX_LOANS", 1):
            server.dispatch("POST", "/loans", {"book_id": first, "member_id": member_id})
            status, data = server.dispatch("POST", "/loans", {"book_id": second, "member_id": member_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member_id = make_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member_id)
        self.assertEqual(data["name"], "Ada")
        self.assertIs(data["suspended"], True)
        self.assertIs(models.find_member(member_id).suspended, True)

    def test_suspended_false_ends_the_suspension(self):
        member_id = make_member()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member_id, "suspended": False}
        )
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_without_id_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}),
        )

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}),
        )

    def test_a_suspended_member_cannot_borrow(self):
        member_id = make_member()
        book_id = make_book()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        status, data = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})
        self.assertIsNone(models.find_loan(book_id))

    def test_a_suspended_member_can_return_a_book(self):
        member_id = make_member()
        book_id = make_book()
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        status, _ = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)

    def test_a_member_can_borrow_again_after_unsuspension(self):
        member_id = make_member()
        book_id = make_book()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        server.dispatch("POST", "/members/suspend", {"id": member_id, "suspended": False})
        status, _ = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        self.assertEqual(status, 201)

    def test_members_can_be_filtered_to_the_suspended(self):
        ada = make_member("Ada")
        bo = make_member("Bo")
        server.dispatch("POST", "/members/suspend", {"id": bo})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [bo])
        _, everyone = server.dispatch("GET", "/members")
        self.assertEqual({m["id"] for m in everyone}, {ada, bo})


class TestSuspensionCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_their_lines(self):
        member_id = make_member()
        code, lines = run_cli("suspend", str(member_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d suspended" % member_id])
        self.assertIs(models.find_member(member_id).suspended, True)

        code, lines = run_cli("unsuspend", str(member_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d can borrow again" % member_id])
        self.assertIs(models.find_member(member_id).suspended, False)

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        for command in ("suspend", "unsuspend"):
            code, lines = run_cli(command, "99")
            self.assertEqual(code, 1)
            self.assertEqual(lines, ["no such member"])

    def test_members_marks_a_suspended_member(self):
        ada = make_member("Ada")
        make_member("Bo")
        run_cli("suspend", str(ada))
        _, lines = run_cli("members")
        marked = [l for l in lines if l.startswith("%d  Ada" % ada)]
        self.assertEqual(len(marked), 1)
        self.assertTrue(marked[0].endswith(" (suspended)"))
        bo_line = [l for l in lines if l.startswith("2  Bo")][0]
        self.assertFalse(bo_line.endswith(" (suspended)"))

    def test_suspended_lists_the_suspended_members_by_id(self):
        ada = make_member("Ada")
        bo = make_member("Bo")
        cy = make_member("Cy")
        run_cli("suspend", str(cy))
        run_cli("suspend", str(ada))
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "%d  Ada" % ada)
        self.assertEqual(lines[1], "%d  Cy" % cy)
        self.assertNotIn(bo, [int(l.split()[0]) for l in lines])

    def test_suspended_prints_nothing_when_nobody_is_suspended(self):
        make_member("Ada")
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [])

    def test_each_new_command_has_help(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
