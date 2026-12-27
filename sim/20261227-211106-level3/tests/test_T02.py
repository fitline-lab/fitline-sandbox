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


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_max_loans_is_set_in_config(self):
        self.assertEqual(config.MAX_LOANS, 3)

    def test_a_member_may_have_max_loans_books(self):
        member = new_member()
        for i in range(config.MAX_LOANS):
            book = new_book("Book %d" % i)
            self.assertEqual(lend(book["id"], member["id"])[0], 201)

    def test_one_more_loan_is_refused_and_nothing_is_lent(self):
        member = new_member()
        for i in range(config.MAX_LOANS):
            lend(new_book("Book %d" % i)["id"], member["id"])
        extra = new_book("Extra")
        status, data = lend(extra["id"], member["id"])
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(extra["id"]))

    def test_the_limit_is_read_when_used(self):
        member = new_member()
        old = config.MAX_LOANS
        self.addCleanup(setattr, config, "MAX_LOANS", old)
        config.MAX_LOANS = 1
        lend(new_book("First")["id"], member["id"])
        status, _ = lend(new_book("Second")["id"], member["id"])
        self.assertEqual(status, 409)

    def test_returning_a_book_frees_a_place(self):
        member = new_member()
        books = [new_book("Book %d" % i) for i in range(config.MAX_LOANS)]
        for book in books:
            lend(book["id"], member["id"])
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(lend(new_book("Late")["id"], member["id"])[0], 201)

    def test_member_json_has_loans_count(self):
        member = new_member()
        self.assertEqual(member["loans"], 0)
        lend(new_book()["id"], member["id"])
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_is_not_suspended(self):
        member = new_member()
        self.assertIs(member["suspended"], False)

    def test_suspend_defaults_to_true(self):
        member = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member["id"])
        self.assertIs(data["suspended"], True)

    def test_suspended_false_lifts_the_suspension(self):
        member = new_member()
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

    def test_suspended_member_cannot_borrow(self):
        member = new_member()
        book = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        self.assertEqual(lend(book["id"], member["id"]),
                         (409, {"error": "the member is suspended"}))
        self.assertIsNone(models.find_loan(book["id"]))

    def test_suspended_member_can_return_a_book(self):
        member = new_member()
        book = new_book()
        lend(book["id"], member["id"])
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        status, _ = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)

    def test_unsuspended_member_can_borrow_again(self):
        member = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member["id"]})
        server.dispatch("POST", "/members/suspend", {"id": member["id"], "suspended": False})
        self.assertEqual(lend(new_book()["id"], member["id"])[0], 201)

    def test_members_filter_by_suspended(self):
        ada = new_member("Ada")
        new_member("Ben")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in data], ["Ada"])
        self.assertIs(data[0]["suspended"], True)

    def test_members_without_filter_gives_everyone(self):
        new_member("Ada")
        new_member("Ben")
        _, data = server.dispatch("GET", "/members")
        self.assertEqual(len(data), 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_a_line(self):
        member = new_member()
        self.assertEqual(run_cli("suspend", str(member["id"])),
                         (0, ["member %d suspended" % member["id"]]))

    def test_unsuspend_prints_a_line(self):
        member = new_member()
        run_cli("suspend", str(member["id"]))
        self.assertEqual(run_cli("unsuspend", str(member["id"])),
                         (0, ["member %d can borrow again" % member["id"]]))
        self.assertIs(models.find_member(member["id"]).suspended, False)

    def test_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "99"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "99"), (1, ["no such member"]))

    def test_members_marks_suspended_members(self):
        ada = new_member("Ada")
        new_member("Ben")
        run_cli("suspend", str(ada["id"]))
        _, lines = run_cli("members")
        self.assertTrue(lines[0].endswith(" (suspended)"))
        self.assertEqual(lines[0], "%d  Ada (suspended)" % ada["id"])
        self.assertFalse(lines[1].endswith(" (suspended)"))

    def test_suspended_lists_only_suspended_members(self):
        ada = new_member("Ada")
        new_member("Ben")
        cy = new_member("Cy")
        run_cli("suspend", str(ada["id"]))
        run_cli("suspend", str(cy["id"]))
        _, lines = run_cli("suspended")
        self.assertEqual(lines, ["%d  Ada" % ada["id"], "%d  Cy" % cy["id"]])

    def test_suspended_prints_nothing_when_none(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_new_commands_have_help_text(self):
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
