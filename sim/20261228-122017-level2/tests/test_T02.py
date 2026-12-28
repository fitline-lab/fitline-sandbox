import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_has_at_most_max_loans_books(self):
        member = new_member()
        for i in range(config.MAX_LOANS):
            book = new_book("Book %d" % i)
            ids = {"book_id": book["id"], "member_id": member["id"]}
            self.assertEqual(server.dispatch("POST", "/loans", ids)[0], 201)
        extra = new_book("One too many")
        status, data = server.dispatch(
            "POST", "/loans", {"book_id": extra["id"], "member_id": member["id"]})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(extra["id"]))

    def test_the_limit_is_read_when_used(self):
        old = config.MAX_LOANS
        self.addCleanup(setattr, config, "MAX_LOANS", old)
        config.MAX_LOANS = 1
        member = new_member()
        first, second = new_book("A"), new_book("B")
        server.dispatch("POST", "/loans", {"book_id": first["id"], "member_id": member["id"]})
        status, _ = server.dispatch(
            "POST", "/loans", {"book_id": second["id"], "member_id": member["id"]})
        self.assertEqual(status, 409)

    def test_a_returned_book_frees_a_place(self):
        member = new_member()
        books = [new_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        status, _ = server.dispatch(
            "POST", "/loans", {"book_id": books[-1]["id"], "member_id": member["id"]})
        self.assertEqual(status, 201)

    def test_loan_count_is_per_member(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        for i in range(config.MAX_LOANS):
            book = new_book("Book %d" % i)
            server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": ada["id"]})
        status, _ = server.dispatch(
            "POST", "/loans", {"book_id": new_book("Mine")["id"], "member_id": bob["id"]})
        self.assertEqual(status, 201)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended_and_has_no_loans(self):
        member = new_member()
        self.assertFalse(member["suspended"])
        self.assertEqual(member["loans"], 0)

    def test_member_shows_its_loan_count(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)

    def test_suspend_defaults_to_true(self):
        member = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertTrue(data["suspended"])

    def test_suspend_false_ends_the_suspension(self):
        member = new_member()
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

    def test_suspended_member_cannot_borrow(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})
        self.assertIsNone(models.find_loan(book["id"]))

    def test_suspended_member_can_return_a_book(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, _ = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)

    def test_unsuspended_member_can_borrow_again(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        status, _ = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(status, 201)

    def test_get_members_filters_suspended(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        _, members = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual([m["id"] for m in members], [bob["id"]])
        _, everyone = server.dispatch("GET", "/members")
        self.assertEqual([m["id"] for m in everyone], [ada["id"], bob["id"]])


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_members_line_marks_a_suspended_member(self):
        models.add_member("Ada")
        models.add_member("Bob")
        models.set_suspended(models.find_member(1), True)
        _, lines = run_cli("members")
        self.assertTrue(lines[0].startswith("1  Ada"))
        self.assertTrue(lines[0].endswith(" (suspended)"))
        self.assertFalse(lines[1].endswith(" (suspended)"))

    def test_suspend_prints_and_returns_zero(self):
        models.add_member("Ada")
        code, lines = run_cli("suspend", "1")
        self.assertEqual(code, 0)
        self.assertIn("member 1 suspended", lines)
        self.assertTrue(models.find_member(1).suspended)

    def test_unsuspend_prints_and_clears_the_suspension(self):
        models.add_member("Ada")
        run_cli("suspend", "1")
        code, lines = run_cli("unsuspend", "1")
        self.assertEqual(code, 0)
        self.assertIn("member 1 can borrow again", lines)
        self.assertFalse(models.find_member(1).suspended)

    def test_unknown_member_prints_no_such_member_and_returns_one(self):
        for command in ("suspend", "unsuspend"):
            code, lines = run_cli(command, "42")
            self.assertEqual(code, 1)
            self.assertIn("no such member", lines)

    def test_suspended_lists_only_suspended_members_by_id(self):
        models.add_member("Ada")
        models.add_member("Bob")
        models.add_member("Cy")
        run_cli("suspend", "3")
        run_cli("suspend", "1")
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("1  Ada"))
        self.assertTrue(lines[1].startswith("3  Cy"))

    def test_suspended_prints_nothing_when_none(self):
        models.add_member("Ada")
        code, lines = run_cli("suspended")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [])

    def test_new_commands_have_help_text(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn("  %s: " % name, text)


if __name__ == "__main__":
    unittest.main()
