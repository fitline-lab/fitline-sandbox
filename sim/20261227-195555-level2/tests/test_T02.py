import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    return server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_has_no_loans_and_is_not_suspended(self):
        member = new_member()
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_count_grows_with_each_loan(self):
        member = new_member()
        lend(new_book("A"), member)
        lend(new_book("B"), member)
        _, data = server.dispatch("GET", "/members")
        found = next(m for m in data if m["id"] == member["id"])
        self.assertEqual(found["loans"], 2)

    def test_a_member_cannot_have_more_than_max_loans(self):
        member = new_member()
        for title in "ABC":
            self.assertEqual(lend(new_book(title), member)[0], 201)
        status, data = lend(new_book("D"), member)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_the_limit_is_read_when_used(self):
        member = new_member()
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(lend(new_book("A"), member)[0], 201)
            self.assertEqual(lend(new_book("B"), member)[0], 409)

    def test_a_returned_book_frees_a_place(self):
        member = new_member()
        books = [new_book(t) for t in "ABC"]
        for book in books:
            lend(book, member)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(new_book("D"), member)[0], 201)

    def test_the_limit_is_per_member(self):
        full = new_member("Ada")
        for title in "ABC":
            lend(new_book(title), full)
        other = new_member("Bob")
        self.assertEqual(lend(new_book("D"), other)[0], 201)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)
        self.assertIs(models.find_member(member["id"]).suspended, True)

    def test_suspended_false_ends_the_suspension(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member["id"], "suspended": False}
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
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(
            lend(book, member),
            (409, {"error": "the member is suspended"}),
        )
        self.assertEqual(models.LOANS, [])

    def test_a_suspended_member_can_return_a_book(self):
        member = new_member()
        book = new_book()
        lend(book, member)
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_a_member_can_borrow_again_after_unsuspension(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(lend(book, member)[0], 201)

    def test_list_members_filters_suspended_with_query(self):
        ada = new_member("Ada")
        bob = new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        status, data = server.dispatch("GET", "/members")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [ada["id"], bob["id"]])
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [bob["id"]])
        self.assertIs(data[0]["suspended"], True)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_and_marks_the_member(self):
        member = new_member()
        code, lines = run_cli("suspend", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d suspended" % member["id"]])
        self.assertIs(models.find_member(member["id"]).suspended, True)

    def test_unsuspend_prints_and_lifts_the_suspension(self):
        member = new_member()
        run_cli("suspend", str(member["id"]))
        code, lines = run_cli("unsuspend", str(member["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d can borrow again" % member["id"]])
        self.assertIs(models.find_member(member["id"]).suspended, False)

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        for command in ("suspend", "unsuspend"):
            code, lines = run_cli(command, "99")
            self.assertEqual(code, 1)
            self.assertEqual(lines, ["no such member"])

    def test_members_marks_a_suspended_member(self):
        ada = new_member("Ada")
        new_member("Bob")
        run_cli("suspend", str(ada["id"]))
        _, lines = run_cli("members")
        self.assertIn("%d  Ada (suspended)" % ada["id"], lines)
        bob_line = next(line for line in lines if "Bob" in line)
        self.assertFalse(bob_line.endswith("(suspended)"))

    def test_suspended_lists_only_suspended_members_by_id(self):
        ada = new_member("Ada")
        new_member("Bob")
        cy = new_member("Cy")
        run_cli("suspend", str(cy["id"]))
        run_cli("suspend", str(ada["id"]))
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(
            lines,
            ["%d  Ada" % ada["id"], "%d  Cy" % cy["id"]],
        )

    def test_suspended_prints_nothing_when_nobody_is_suspended(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_each_new_command_has_help_text(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn(name, cli.COMMANDS)
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
