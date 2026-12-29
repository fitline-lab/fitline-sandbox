import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def lend(self, book, member):
        return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})

    def test_a_member_may_have_max_loans_books(self):
        member = new_member()
        for _ in range(config.MAX_LOANS):
            self.assertEqual(self.lend(new_book(), member)[0], 201)

    def test_a_loan_past_the_limit_is_refused_and_nothing_is_lent(self):
        member = new_member()
        for _ in range(config.MAX_LOANS):
            self.lend(new_book(), member)
        extra = new_book("Emma")
        self.assertEqual(self.lend(extra, member), (409, {"error": "the member has too many loans"}))
        self.assertIsNone(models.find_loan(extra["id"]))
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_the_limit_is_read_when_used(self):
        member = new_member()
        old = config.MAX_LOANS
        self.addCleanup(setattr, config, "MAX_LOANS", old)
        config.MAX_LOANS = 1
        self.assertEqual(self.lend(new_book(), member)[0], 201)
        self.assertEqual(self.lend(new_book("Emma"), member)[0], 409)

    def test_a_returned_book_frees_a_place(self):
        member = new_member()
        for _ in range(config.MAX_LOANS):
            self.lend(new_book(), member)
        server.dispatch("POST", "/returns", {"book_id": models.LOANS[0].book_id})
        self.assertEqual(self.lend(new_book("Emma"), member)[0], 201)

    def test_member_object_shows_loan_count_and_suspension(self):
        member = new_member()
        self.assertEqual(member["suspended"], False)
        self.assertEqual(member["loans"], 0)
        self.lend(new_book(), member)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["loans"], 1)
        self.assertEqual(listed[0]["suspended"], False)


class TestSuspend(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)

    def test_suspended_false_ends_the_suspension(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_missing_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}),
                         (400, {"error": "id is needed"}))

    def test_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}),
                         (404, {"error": "no such member"}))

    def test_a_suspended_member_cannot_borrow(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, data = server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual((status, data), (409, {"error": "the member is suspended"}))
        self.assertIsNone(models.find_loan(book["id"]))

    def test_a_suspended_member_can_return_a_book(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"]})[0], 200)

    def test_unsuspended_member_can_borrow_again(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})[0], 201)

    def test_suspended_filter_lists_only_suspended_members(self):
        ada = new_member("Ada")
        new_member("Bo")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in data], [ada["id"]])
        self.assertEqual(len(server.dispatch("GET", "/members")[1]), 2)


class TestSuspendCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_and_unsuspend_prints(self):
        member = new_member()
        self.assertEqual(run_cli("suspend", str(member["id"])),
                         (0, "member %d suspended\n" % member["id"]))
        self.assertEqual(run_cli("unsuspend", str(member["id"])),
                         (0, "member %d can borrow again\n" % member["id"]))

    def test_unknown_id_prints_no_such_member_and_returns_1(self):
        code, text = run_cli("suspend", "99")
        self.assertEqual(code, 1)
        self.assertEqual(text, "no such member\n")
        code, text = run_cli("unsuspend", "99")
        self.assertEqual(code, 1)
        self.assertEqual(text, "no such member\n")

    def test_members_marks_suspended_members(self):
        ada = new_member("Ada")
        new_member("Bo")
        run_cli("suspend", str(ada["id"]))
        _, text = run_cli("members")
        self.assertIn("1  Ada (suspended)\n", text)
        self.assertIn("2  Bo\n", text)
        self.assertNotIn("Bo (suspended)", text)

    def test_suspended_lists_suspended_members_by_id(self):
        ada = new_member("Ada")
        bo = new_member("Bo")
        new_member("Cy")
        run_cli("suspend", str(bo["id"]))
        run_cli("suspend", str(ada["id"]))
        self.assertEqual(run_cli("suspended"), (0, "1  Ada\n2  Bo\n"))

    def test_suspended_prints_nothing_when_none(self):
        new_member()
        self.assertEqual(run_cli("suspended"), (0, ""))

    def test_new_commands_have_help_text(self):
        _, text = run_cli()
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn(name, text)
