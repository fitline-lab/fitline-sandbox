"""Fines for late returns."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book_and_member(name="Ada"):
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": name})
    return book["id"], member["id"]


def lend(book_id, member_id, on=None):
    body = {"book_id": book_id, "member_id": member_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/loans", body)


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def pay(member_id, amount):
    return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineOnReturn(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()

    def test_a_return_on_time_has_no_fine(self):
        lend(self.book_id, self.member_id, "2026-03-01")  # due 2026-03-15
        status, answer = give_back(self.book_id, "2026-03-15")
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)
        self.assertEqual(server.dispatch("GET", "/members", None)[1][0]["owes"], 0)

    def test_a_late_return_charges_per_day(self):
        lend(self.book_id, self.member_id, "2026-03-01")  # due 2026-03-15
        status, answer = give_back(self.book_id, "2026-03-18")  # 3 days late
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(server.dispatch("GET", "/members", None)[1][0]["owes"],
                         3 * config.FINE_PER_DAY)

    def test_the_fine_is_capped(self):
        lend(self.book_id, self.member_id, "2026-01-01")  # due 2026-01-15
        _, answer = give_back(self.book_id, "2026-12-28")
        self.assertEqual(answer["fine"], config.MAX_FINE)

    def test_the_fine_follows_the_setting_when_it_changes(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        with mock.patch.object(config, "FINE_PER_DAY", 10):
            _, answer = give_back(self.book_id, "2026-03-17")  # 2 days late
        self.assertEqual(answer["fine"], 20)

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        status, data = give_back(self.book_id, "2026-13-01")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertTrue(models.is_out(self.book_id))

    def test_a_return_keeps_the_loan_fields(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        _, answer = give_back(self.book_id, "2026-03-16")
        self.assertEqual(answer["book_id"], self.book_id)
        self.assertEqual(answer["member_id"], self.member_id)
        self.assertEqual(answer["due"], "2026-03-15")

    def test_fines_add_up_over_returns(self):
        book2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]["id"]
        lend(self.book_id, self.member_id, "2026-03-01")
        lend(book2, self.member_id, "2026-03-01")
        give_back(self.book_id, "2026-03-16")  # 1 day
        give_back(book2, "2026-03-17")  # 2 days
        owes = server.dispatch("GET", "/members", None)[1][0]["owes"]
        self.assertEqual(owes, 3 * config.FINE_PER_DAY)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()
        lend(self.book_id, self.member_id, "2026-03-01")
        give_back(self.book_id, "2026-03-31")  # 16 days late: 400 cents
        self.owed = models.MEMBERS[0].owes

    def test_a_payment_takes_off_what_is_owed(self):
        status, member = pay(self.member_id, 100)
        self.assertEqual(status, 200)
        self.assertEqual(member["owes"], self.owed - 100)
        self.assertEqual(member["id"], self.member_id)

    def test_paying_more_than_owed_is_refused(self):
        status, data = pay(self.member_id, self.owed + 1)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(models.MEMBERS[0].owes, self.owed)

    def test_paying_the_whole_fine_leaves_nothing(self):
        status, member = pay(self.member_id, self.owed)
        self.assertEqual(status, 200)
        self.assertEqual(member["owes"], 0)

    def test_an_amount_that_is_not_a_whole_number_above_0_is_refused(self):
        for amount in (0, -5, 2.5, "5", None, True):
            with self.subTest(amount=amount):
                status, data = pay(self.member_id, amount)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(models.MEMBERS[0].owes, self.owed)

    def test_no_such_member_is_404(self):
        status, data = pay(999, 10)
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        add_book_and_member()
        self.assertEqual(server.dispatch("GET", "/fines", None), (200, []))

    def test_a_new_member_owes_0(self):
        _, member = server.dispatch("POST", "/members", {"name": "Bo"})
        self.assertEqual(member["owes"], 0)

    def test_fines_list_the_most_first_then_by_id(self):
        models.MEMBERS.append(models.Member(1, "Ada", owes=100))
        models.MEMBERS.append(models.Member(2, "Bo", owes=0))
        models.MEMBERS.append(models.Member(3, "Cy", owes=300))
        models.MEMBERS.append(models.Member(4, "Di", owes=100))
        status, rows = server.dispatch("GET", "/fines", None)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(r["member_id"], r["name"], r["owes"]) for r in rows],
            [(3, "Cy", 300), (1, "Ada", 100), (4, "Di", 100)],
        )

    def test_the_fines_command_prints_the_same_order(self):
        models.MEMBERS.append(models.Member(1, "Ada", owes=100))
        models.MEMBERS.append(models.Member(2, "Bo", owes=250))
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  Bo  250", "1  Ada  100"])

    def test_the_fines_command_says_no_fines(self):
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member("Ada")
        models.MEMBERS.append(models.Member(2, "Bo"))

    def test_members_shows_what_a_member_owes_at_the_end(self):
        models.MEMBERS[0].owes = 100
        _, lines = run_cli("members")
        self.assertTrue(lines[0].endswith(" owes 100"))
        self.assertTrue(lines[0].startswith("1  Ada"))
        self.assertFalse(lines[1].endswith(" owes 0"))
        self.assertNotIn(" owes ", lines[1])

    def test_pay_prints_what_is_left(self):
        models.MEMBERS[0].owes = 100
        code, lines = run_cli("pay", str(self.member_id), "40")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member 1 owes 60"])

    def test_pay_prints_the_route_message_and_returns_1(self):
        models.MEMBERS[0].owes = 100
        code, lines = run_cli("pay", "1", "500")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        code, lines = run_cli("pay", "9", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])
        code, lines = run_cli("pay", "1", "abc")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_commands_have_help_text(self):
        self.assertIn("fines", cli.COMMANDS)
        self.assertIn("pay", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["fines"][1])
        self.assertIn("MEMBER_ID AMOUNT", cli.COMMANDS["pay"][1])


if __name__ == "__main__":
    unittest.main()
