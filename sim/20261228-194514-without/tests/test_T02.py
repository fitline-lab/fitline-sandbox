import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanLimit(unittest.TestCase):
    def setUp(self):
        models.reset()

    def book(self, title):
        return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]

    def member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def lend(self, book, member):
        return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})

    def test_a_member_may_not_have_more_than_max_loans(self):
        ada = self.member()
        books = [self.book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            self.assertEqual(self.lend(book, ada)[0], 201)
        status, data = self.lend(books[-1], ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many loans"})
        self.assertIsNone(models.find_loan(books[-1]["id"]))

    def test_returning_a_book_makes_room_for_another(self):
        ada = self.member()
        books = [self.book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book in books[:config.MAX_LOANS]:
            self.lend(book, ada)
        server.dispatch("POST", "/returns", {"book_id": books[0]["id"]})
        self.assertEqual(self.lend(books[-1], ada)[0], 201)

    def test_the_limit_is_read_from_config(self):
        ada = self.member()
        old = config.MAX_LOANS
        config.MAX_LOANS = 1
        try:
            self.assertEqual(self.lend(self.book("One"), ada)[0], 201)
            self.assertEqual(self.lend(self.book("Two"), ada)[0], 409)
        finally:
            config.MAX_LOANS = old

    def test_member_has_suspended_and_loans_fields(self):
        ada = self.member()
        self.assertFalse(ada["suspended"])
        self.assertEqual(ada["loans"], 0)
        self.lend(self.book("Dune"), ada)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)
        self.assertFalse(members[0]["suspended"])


class TestSuspension(unittest.TestCase):
    def setUp(self):
        models.reset()

    def member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def book(self, title):
        return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        ada = self.member()
        status, data = server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], ada["id"])
        self.assertTrue(data["suspended"])

    def test_suspended_false_lifts_the_suspension(self):
        ada = self.member()
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("POST", "/members/suspend", {"id": ada["id"], "suspended": False})
        self.assertEqual(status, 200)
        self.assertFalse(data["suspended"])

    def test_suspend_without_id_is_400(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {}),
                         (400, {"error": "id is needed"}))

    def test_suspend_unknown_member_is_404(self):
        self.assertEqual(server.dispatch("POST", "/members/suspend", {"id": 99}),
                         (404, {"error": "no such member"}))

    def test_suspended_member_cannot_borrow(self):
        ada = self.member()
        dune = self.book("Dune")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("POST", "/loans", {"book_id": dune["id"], "member_id": ada["id"]})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})
        self.assertIsNone(models.find_loan(dune["id"]))

    def test_suspended_member_can_return_a_book(self):
        ada = self.member()
        dune = self.book("Dune")
        server.dispatch("POST", "/loans", {"book_id": dune["id"], "member_id": ada["id"]})
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": dune["id"]})[0], 200)

    def test_members_can_be_filtered_to_suspended(self):
        ada = self.member("Ada")
        self.member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        status, data = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["name"] for m in data], ["Ada"])

    def test_unfiltered_members_include_everyone(self):
        self.member("Ada")
        self.member("Bob")
        _, data = server.dispatch("GET", "/members")
        self.assertEqual(len(data), 2)


class TestSuspensionCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_prints_and_unsuspend_prints(self):
        models.add_member("Ada")
        self.assertEqual(run_cli("suspend", "1"), (0, ["member 1 suspended"]))
        self.assertEqual(run_cli("unsuspend", "1"), (0, ["member 1 can borrow again"]))
        self.assertFalse(models.find_member(1).suspended)

    def test_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "7"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "7"), (1, ["no such member"]))

    def test_members_line_marks_suspended_members(self):
        models.add_member("Ada")
        models.add_member("Bob")
        models.set_suspended(1, True)
        _, lines = run_cli("members")
        self.assertEqual(lines[0], "1  Ada (suspended)")
        self.assertEqual(lines[1], "2  Bob")

    def test_suspended_lists_suspended_members_by_id(self):
        models.add_member("Ada")
        models.add_member("Bob")
        models.add_member("Cy")
        models.set_suspended(3, True)
        models.set_suspended(1, True)
        self.assertEqual(run_cli("suspended"), (0, ["1  Ada", "3  Cy"]))

    def test_suspended_prints_nothing_when_none(self):
        models.add_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_each_new_command_has_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertTrue(any(line.strip().startswith(name + ":") for line in lines), name)


if __name__ == "__main__":
    unittest.main()
