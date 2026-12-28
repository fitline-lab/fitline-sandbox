import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    _, data = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return data["id"]


def new_member(name="Ada"):
    _, data = server.dispatch("POST", "/members", {"name": name})
    return data["id"]


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


class TestMemberFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_new_member_is_not_suspended_and_has_no_loans(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertIn("suspended", member)
        self.assertIs(member["suspended"], False)
        self.assertEqual(member["loans"], 0)

    def test_loans_count_follows_lending_and_returning(self):
        member_id = new_member()
        book_id = new_book()
        lend(book_id, member_id)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 1)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["loans"], 0)


class TestSuspendRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_defaults_to_true_and_answers_the_member(self):
        member_id = new_member("Ada")
        status, data = server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member_id)
        self.assertEqual(data["name"], "Ada")
        self.assertIs(data["suspended"], True)
        self.assertIs(models.find_member(member_id).suspended, True)

    def test_suspended_false_ends_the_suspension(self):
        member_id = new_member()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        status, data = server.dispatch(
            "POST", "/members/suspend", {"id": member_id, "suspended": False}
        )
        self.assertEqual(status, 200)
        self.assertIs(data["suspended"], False)

    def test_without_id_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {}),
            (400, {"error": "id is needed"}),
        )

    def test_unknown_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/members/suspend", {"id": 99}),
            (404, {"error": "no such member"}),
        )


class TestLoanRules(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_suspended_member_cannot_borrow(self):
        member_id = new_member()
        book_id = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(
            lend(book_id, member_id),
            (409, {"error": "the member is suspended"}),
        )
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])

    def test_a_suspended_member_can_return_a_book(self):
        member_id = new_member()
        book_id = new_book()
        lend(book_id, member_id)
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book_id})[0], 200)

    def test_a_member_at_the_limit_cannot_borrow_more(self):
        member_id = new_member()
        book_ids = [new_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book_id in book_ids[:config.MAX_LOANS]:
            self.assertEqual(lend(book_id, member_id)[0], 201)
        self.assertEqual(
            lend(book_ids[-1], member_id),
            (409, {"error": "the member has too many loans"}),
        )
        self.assertEqual(len(models.LOANS), config.MAX_LOANS)

    def test_returning_a_book_makes_room_for_another(self):
        member_id = new_member()
        book_ids = [new_book("Book %d" % i) for i in range(config.MAX_LOANS + 1)]
        for book_id in book_ids[:config.MAX_LOANS]:
            lend(book_id, member_id)
        server.dispatch("POST", "/returns", {"book_id": book_ids[0]})
        self.assertEqual(lend(book_ids[-1], member_id)[0], 201)

    def test_the_limit_is_read_from_config_when_used(self):
        member_id = new_member()
        book_ids = [new_book("Book %d" % i) for i in range(2)]
        with mock.patch.object(config, "MAX_LOANS", 1):
            self.assertEqual(lend(book_ids[0], member_id)[0], 201)
            self.assertEqual(lend(book_ids[1], member_id)[0], 409)

    def test_a_member_not_suspended_again_can_borrow(self):
        member_id = new_member()
        book_id = new_book()
        server.dispatch("POST", "/members/suspend", {"id": member_id})
        server.dispatch("POST", "/members/suspend", {"id": member_id, "suspended": False})
        self.assertEqual(lend(book_id, member_id)[0], 201)


class TestListSuspended(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspended_yes_gives_only_the_suspended_members(self):
        ada = new_member("Ada")
        new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": ada})
        status, members = server.dispatch("GET", "/members?suspended=yes")
        self.assertEqual(status, 200)
        self.assertEqual([m["id"] for m in members], [ada])
        self.assertIs(members[0]["suspended"], True)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_suspend_and_unsuspend_print_their_lines(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspend", "1"), (0, ["member 1 suspended"]))
        self.assertEqual(run_cli("unsuspend", "1"), (0, ["member 1 can borrow again"]))
        self.assertIs(models.find_member(1).suspended, False)

    def test_an_unknown_id_prints_no_such_member_and_returns_1(self):
        self.assertEqual(run_cli("suspend", "9"), (1, ["no such member"]))
        self.assertEqual(run_cli("unsuspend", "9"), (1, ["no such member"]))

    def test_members_marks_a_suspended_member(self):
        new_member("Ada")
        run_cli("suspend", "1")
        _, lines = run_cli("members")
        self.assertEqual(lines, ["1  Ada (suspended)"])

    def test_suspended_lists_suspended_members_by_id(self):
        new_member("Ada")
        new_member("Bob")
        new_member("Cy")
        run_cli("suspend", "3")
        run_cli("suspend", "1")
        self.assertEqual(run_cli("suspended"), (0, ["1  Ada", "3  Cy"]))

    def test_suspended_prints_nothing_when_none_is_suspended(self):
        new_member("Ada")
        self.assertEqual(run_cli("suspended"), (0, []))

    def test_each_new_command_has_a_help_text(self):
        _, help_lines = run_cli()
        for name in ("suspend", "unsuspend", "suspended"):
            self.assertIn(name, cli.COMMANDS)
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)
            self.assertTrue(any(line.strip().startswith(name + ":") for line in help_lines))


if __name__ == "__main__":
    unittest.main()
