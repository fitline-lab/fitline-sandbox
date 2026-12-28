import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "A"})
    return book["id"]


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


class TestLoanLimitAndSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_settings_has_max_loans(self):
        self.assertEqual(config.MAX_LOANS, 3)

    def test_new_member_is_not_suspended_and_has_no_loans(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_member_list_shows_loan_count(self):
        member_id = new_member()
        lend(new_book("One"), member_id)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)

    def test_loan_limit_refuses_the_fourth_book(self):
        member_id = new_member()
        for i in range(config.MAX_LOANS):
            self.assertEqual(lend(new_book("B%d" % i), member_id)[0], 201)
        fourth = new_book("Fourth")
        self.assertEqual(
            lend(fourth, member_id),
            (409, {"error": "the member has too many loans"}),
        )
        self.assertIsNone(models.find_loan(fourth))

    def test_loan_limit_follows_config(self):
        old = config.MAX_LOANS
        config.MAX_LOANS = 1
        try:
            member_id = new_member()
            self.assertEqual(lend(new_book("A"), member_id)[0], 201)
            self.assertEqual(lend(new_book("B"), member_id)[0], 409)
        finally:
            config.MAX_LOANS = old

    def test_returning_a_book_frees_a_place(self):
        member_id = new_member()
        ids = [new_book("B%d" % i) for i in range(config.MAX_LOANS + 1)]
        for book_id in ids[:config.MAX_LOANS]:
            lend(book_id, member_id)
        self.assertEqual(lend(ids[-1], member_id)[0], 409)
        server.dispatch("POST", "/returns", {"book_id": ids[0]})
        self.assertEqual(lend(ids[-1], member_id)[0], 201)

    def test_suspend_route_suspends_by_default(self):
        member_id = new_member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member_id)
        self.assertIs(data["suspended"], True)

    def test_suspend_route_false_ends_suspension(self):
        member_id = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member_id, "suspended": False}
        )
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_suspend_route_needs_id(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}),
        )

    def test_suspend_route_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}),
        )

    def test_suspended_member_cannot_borrow(self):
        member_id = new_member()
        book_id = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(
            lend(book_id, member_id),
            (409, {"error": "the member is suspended"}),
        )
        self.assertIsNone(models.find_loan(book_id))

    def test_suspended_member_can_return_books(self):
        member_id = new_member()
        book_id = new_book()
        lend(book_id, member_id)
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book_id})[0], 200)

    def test_unsuspended_member_can_borrow_again(self):
        member_id = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        server.dispatch("POST", "/members/suspend", {"id": member_id, "suspended": False})
        self.assertEqual(lend(new_book(), member_id)[0], 201)

    def test_members_filter_by_suspended(self):
        ada = new_member("Ada")
        new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada})
        status, members = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in members], [ada])

    def test_cli_suspend_and_unsuspend(self):
        member_id = new_member()
        self.assertEqual(run_cli("suspend", str(member_id)),
                         (0, ["member %d suspended" % member_id]))
        self.assertEqual(run_cli("unsuspend", str(member_id)),
                         (0, ["member %d can borrow again" % member_id]))
        self.assertIs(models.find_member(member_id).suspended, False)

    def test_cli_unknown_member_returns_1(self):
        self.assertEqual(run_cli("suspend", "99"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "99"), (1, ["no such member"]))

    def test_cli_members_marks_suspended(self):
        ada = new_member("Ada")
        new_member("Bob")
        models.set_suspended(models.find_member(ada), True)
        _, lines = run_cli("members")
        self.assertEqual(lines[0], "%d  Ada (suspended)" % ada)
        self.assertEqual(lines[1], "2  Bob")

    def test_cli_suspended_lists_only_suspended(self):
        ada = new_member("Ada")
        new_member("Bob")
        models.set_suspended(models.find_member(ada), True)
        self.assertEqual(run_cli("suspended"), (0, ["%d  Ada" % ada]))

    def test_cli_suspended_prints_nothing_when_none(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))
