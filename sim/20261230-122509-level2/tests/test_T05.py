"""Fines for late returns: the model, the HTTP routes and the command line."""

import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def lend(book_id, member_id, on="2026-01-01"):
    """Lend the book on the day on; the loan is due 14 days later."""
    status, loan = server.dispatch(
        "POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})
    assert status == 201, loan
    return loan


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def owes_of(member_id):
    _, members = server.dispatch("GET", "/members")
    return next(m["owes"] for m in members if m["id"] == member_id)


class TestFineOnReturn(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()
        self.book = new_book()

    def test_a_return_on_the_due_day_has_no_fine(self):
        lend(self.book["id"], self.member["id"], on="2026-01-01")  # due 2026-01-15
        status, data = give_back(self.book["id"], on="2026-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(owes_of(self.member["id"]), 0)

    def test_a_late_return_costs_a_fine_per_day(self):
        lend(self.book["id"], self.member["id"], on="2026-01-01")  # due 2026-01-15
        status, data = give_back(self.book["id"], on="2026-01-20")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(owes_of(self.member["id"]), 5 * config.FINE_PER_DAY)

    def test_the_fine_is_capped(self):
        lend(self.book["id"], self.member["id"], on="2026-01-01")
        _, data = give_back(self.book["id"], on="2027-06-01")
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(owes_of(self.member["id"]), config.MAX_FINE)

    def test_the_settings_are_read_when_used(self):
        lend(self.book["id"], self.member["id"], on="2026-01-01")
        with mock.patch.object(config, "FINE_PER_DAY", 10):
            _, data = give_back(self.book["id"], on="2026-01-20")
        self.assertEqual(data["fine"], 50)

    def test_the_return_day_is_today_by_default(self):
        today = date.today()
        lend(self.book["id"], self.member["id"],
             on=(today - timedelta(days=20)).isoformat())  # due 6 days ago
        status, data = give_back(self.book["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 6 * config.FINE_PER_DAY)

    def test_fines_add_up_over_returns(self):
        other = new_book("Emma")
        lend(self.book["id"], self.member["id"], on="2026-01-01")
        lend(other["id"], self.member["id"], on="2026-01-01")
        give_back(self.book["id"], on="2026-01-16")  # 1 day
        give_back(other["id"], on="2026-01-18")      # 3 days
        self.assertEqual(owes_of(self.member["id"]), 4 * config.FINE_PER_DAY)

    def test_a_bad_on_is_refused_and_the_book_stays_out(self):
        lend(self.book["id"], self.member["id"], on="2026-01-01")
        for on in ["2026-13-01", "yesterday", 20260120]:
            with self.subTest(on=on):
                status, data = give_back(self.book["id"], on=on)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
                self.assertIsNotNone(models.find_loan(self.book["id"]))
        self.assertEqual(owes_of(self.member["id"]), 0)

    def test_a_new_member_owes_nothing(self):
        self.assertEqual(self.member["owes"], 0)
        self.assertIsInstance(self.member["owes"], int)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()
        self.book = new_book()
        lend(self.book["id"], self.member["id"], on="2026-01-01")
        give_back(self.book["id"], on="2026-01-20")  # owes 125

    def pay(self, amount, member_id=None):
        body = {"member_id": self.member["id"] if member_id is None else member_id,
                "amount": amount}
        return server.dispatch("POST", "/payments", body)

    def test_a_payment_takes_money_off_what_is_owed(self):
        status, data = self.pay(25)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member["id"])
        self.assertEqual(data["owes"], 100)
        self.assertEqual(owes_of(self.member["id"]), 100)

    def test_paying_exactly_what_is_owed_clears_it(self):
        status, data = self.pay(125)
        self.assertEqual(status, 200)
        self.assertEqual(data["owes"], 0)

    def test_no_such_member_is_404(self):
        self.assertEqual(self.pay(25, member_id=999), (404, {"error": "no such member"}))

    def test_the_amount_must_be_a_whole_number_above_0(self):
        for amount in [0, -5, "5", 2.5, True, None]:
            with self.subTest(amount=amount):
                status, data = self.pay(amount)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "amount must be a whole number above 0")
        self.assertEqual(owes_of(self.member["id"]), 125)

    def test_more_than_is_owed_is_refused(self):
        status, data = self.pay(126)
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "that is more than the member owes")
        self.assertEqual(owes_of(self.member["id"]), 125)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owe(self, name, owes):
        member = new_member(name)
        models.find_member(member["id"]).owes = owes
        return member

    def test_no_fines_is_an_empty_list(self):
        new_member()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_only_members_who_owe_are_listed_most_first_then_by_id(self):
        a = self.owe("Ada", 100)
        b = self.owe("Ben", 300)
        c = self.owe("Cy", 100)
        self.owe("Dee", 0)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual([(f["member_id"], f["name"], f["owes"]) for f in data],
                         [(b["id"], "Ben", 300), (a["id"], "Ada", 100), (c["id"], "Cy", 100)])


class TestFinesOnTheCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_fines_says_so_when_nobody_owes(self):
        self.assertEqual(self.run_cli("fines"), (0, ["no fines"]))

    def test_fines_prints_id_name_and_owes_most_first(self):
        ada = new_member("Ada")
        ben = new_member("Ben")
        models.find_member(ada["id"]).owes = 100
        models.find_member(ben["id"]).owes = 300
        code, lines = self.run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ben  300" % ben["id"], "%d  Ada  100" % ada["id"]])

    def test_members_line_of_a_member_who_owes_ends_with_owes(self):
        ada = new_member("Ada")
        models.find_member(ada["id"]).owes = 100
        _, lines = self.run_cli("members")
        self.assertTrue(lines[0].endswith(" owes 100"), lines)

    def test_members_line_of_a_member_who_owes_nothing_has_no_owes(self):
        new_member("Ada")
        _, lines = self.run_cli("members")
        self.assertNotIn(" owes ", lines[0])

    def test_pay_prints_what_is_left(self):
        ada = new_member("Ada")
        models.find_member(ada["id"]).owes = 100
        code, lines = self.run_cli("pay", str(ada["id"]), "25")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 75" % ada["id"]])

    def test_pay_prints_the_refusal_and_returns_1(self):
        ada = new_member("Ada")
        models.find_member(ada["id"]).owes = 100
        code, lines = self.run_cli("pay", str(ada["id"]), "500")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])

    def test_pay_with_no_such_member_returns_1(self):
        code, lines = self.run_cli("pay", "999", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_pay_with_a_bad_amount_returns_1(self):
        ada = new_member("Ada")
        code, lines = self.run_cli("pay", str(ada["id"]), "lots")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_the_new_commands_have_help_text(self):
        for name in ["fines", "pay"]:
            with self.subTest(command=name):
                _, text = cli.COMMANDS[name]
                self.assertTrue(text)


class TestStores(unittest.TestCase):
    def test_reset_clears_owed_money_with_the_members(self):
        member = new_member()
        models.find_member(member["id"]).owes = 50
        models.reset()
        self.assertEqual(models.MEMBERS, [])


if __name__ == "__main__":
    unittest.main()
