"""Fines for late returns, payments and the fines list."""

import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend_book(member_id, on="2026-12-01", title="Dune"):
    """Add a book, lend it to the member on the day on, and return the book id."""
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    status, loan = server.dispatch("POST", "/loans",
                                   {"book_id": book["id"], "member_id": member_id, "on": on})
    assert status == 201, loan
    return book["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def member_owing(member_id, cents):
    """Make the member owe cents: lend a book on 2026-01-01 (due 2026-01-15) and return it
    late by cents / FINE_PER_DAY days. cents must be a multiple of FINE_PER_DAY, at most MAX_FINE."""
    book_id = lend_book(member_id, on="2026-01-01")
    day = date(2026, 1, 15) + timedelta(days=cents // config.FINE_PER_DAY)
    status, answer = server.dispatch("POST", "/returns",
                                     {"book_id": book_id, "on": day.isoformat()})
    assert status == 200 and answer["fine"] == cents, answer


class TestFineSettings(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_settings_are_in_config(self):
        self.assertEqual(config.FINE_PER_DAY, 25)
        self.assertEqual(config.MAX_FINE, 1000)

    def test_fine_for_counts_days_after_the_due_day(self):
        loan = models.Loan(1, 1, date(2026, 12, 1), date(2026, 12, 15))
        self.assertEqual(models.fine_for(loan, date(2026, 12, 15)), 0)
        self.assertEqual(models.fine_for(loan, date(2026, 12, 10)), 0)
        self.assertEqual(models.fine_for(loan, date(2026, 12, 16)), 25)
        self.assertEqual(models.fine_for(loan, date(2026, 12, 18)), 75)

    def test_fine_for_is_capped(self):
        loan = models.Loan(1, 1, date(2026, 12, 1), date(2026, 12, 15))
        self.assertEqual(models.fine_for(loan, date(2027, 1, 30)), 1000)

    def test_the_settings_are_read_when_used(self):
        loan = models.Loan(1, 1, date(2026, 12, 1), date(2026, 12, 15))
        with mock.patch.object(config, "FINE_PER_DAY", 10), \
                mock.patch.object(config, "MAX_FINE", 30):
            self.assertEqual(models.fine_for(loan, date(2026, 12, 16)), 10)
            self.assertEqual(models.fine_for(loan, date(2026, 12, 30)), 30)


class TestReturnsWithFines(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_return_on_time_has_no_fine(self):
        member = new_member()
        book_id = lend_book(member["id"], on="2026-12-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-12-15"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)
        self.assertEqual(server.dispatch("GET", "/members")[1][0]["owes"], 0)

    def test_a_late_return_costs_the_fine_and_the_member_owes_it(self):
        member = new_member()
        book_id = lend_book(member["id"], on="2026-12-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-12-18"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 75)
        self.assertEqual(answer["book_id"], book_id)
        self.assertEqual(answer["member_id"], member["id"])
        self.assertEqual(server.dispatch("GET", "/members")[1][0]["owes"], 75)

    def test_fines_add_up_over_returns(self):
        member = new_member()
        first = lend_book(member["id"], on="2026-12-01", title="A")
        second = lend_book(member["id"], on="2026-12-01", title="B")
        server.dispatch("POST", "/returns", {"book_id": first, "on": "2026-12-16"})
        server.dispatch("POST", "/returns", {"book_id": second, "on": "2026-12-17"})
        self.assertEqual(models.find_member(member["id"]).owes, 75)

    def test_the_fine_is_capped_at_max_fine(self):
        member = new_member()
        book_id = lend_book(member["id"], on="2026-01-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-12-29"})
        self.assertEqual(answer["fine"], config.MAX_FINE)
        self.assertEqual(models.find_member(member["id"]).owes, config.MAX_FINE)

    def test_on_defaults_to_today(self):
        member = new_member()
        book_id = lend_book(member["id"], on="2026-01-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], config.MAX_FINE)

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        member = new_member()
        book_id = lend_book(member["id"])
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "29/12/2026"})
        self.assertEqual(status, 400)
        self.assertEqual(answer["error"], "on must be a date, YYYY-MM-DD")
        self.assertTrue(models.is_out(book_id))
        self.assertEqual(models.find_member(member["id"]).owes, 0)


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_nothing(self):
        member = new_member()
        self.assertEqual(member["owes"], 0)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 0)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()
        member_owing(self.member["id"], 100)

    def test_a_payment_takes_money_off_what_is_owed(self):
        status, answer = server.dispatch("POST", "/payments",
                                         {"member_id": self.member["id"], "amount": 40})
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], self.member["id"])
        self.assertEqual(answer["owes"], 60)
        self.assertEqual(models.find_member(self.member["id"]).owes, 60)

    def test_paying_all_of_it_leaves_nothing(self):
        status, answer = server.dispatch("POST", "/payments",
                                         {"member_id": self.member["id"], "amount": 100})
        self.assertEqual(status, 200)
        self.assertEqual(answer["owes"], 0)

    def test_no_such_member_is_404(self):
        status, answer = server.dispatch("POST", "/payments", {"member_id": 999, "amount": 10})
        self.assertEqual(status, 404)
        self.assertEqual(answer, {"error": "no such member"})

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        for amount in (0, -5, 1.5, "10", None, True):
            status, answer = server.dispatch("POST", "/payments",
                                             {"member_id": self.member["id"], "amount": amount})
            self.assertEqual(status, 400, amount)
            self.assertEqual(answer, {"error": "amount must be a whole number above 0"})
        self.assertEqual(models.find_member(self.member["id"]).owes, 100)

    def test_more_than_the_member_owes_is_400(self):
        status, answer = server.dispatch("POST", "/payments",
                                         {"member_id": self.member["id"], "amount": 101})
        self.assertEqual(status, 400)
        self.assertEqual(answer, {"error": "that is more than the member owes"})
        self.assertEqual(models.find_member(self.member["id"]).owes, 100)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        new_member()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_the_most_owed_first_then_by_id_and_only_those_above_0(self):
        ada = new_member("Ada")
        ben = new_member("Ben")
        cy = new_member("Cy")
        dee = new_member("Dee")
        member_owing(ben["id"], 50)
        member_owing(ada["id"], 50)
        member_owing(cy["id"], 100)
        status, fines = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(fines, [
            {"member_id": cy["id"], "name": "Cy", "owes": 100},
            {"member_id": ada["id"], "name": "Ada", "owes": 50},
            {"member_id": ben["id"], "name": "Ben", "owes": 50},
        ])
        self.assertNotIn(dee["id"], [f["member_id"] for f in fines])

    def test_a_paid_member_leaves_the_list(self):
        ada = new_member("Ada")
        member_owing(ada["id"], 25)
        server.dispatch("POST", "/payments", {"member_id": ada["id"], "amount": 25})
        self.assertEqual(server.dispatch("GET", "/fines")[1], [])


class TestFinesCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_prints_no_fines_when_nobody_owes(self):
        new_member()
        self.assertEqual(run_cli("fines"), (0, ["no fines"]))

    def test_fines_prints_the_lines_most_first(self):
        ada = new_member("Ada")
        ben = new_member("Ben")
        member_owing(ada["id"], 25)
        member_owing(ben["id"], 75)
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ben  75" % ben["id"], "%d  Ada  25" % ada["id"]])

    def test_members_shows_owes_at_the_end_of_a_line_of_a_member_who_owes(self):
        ada = new_member("Ada")
        new_member("Ben")
        member_owing(ada["id"], 100)
        _, lines = run_cli("members")
        self.assertTrue(lines[0].endswith(" owes 100"), lines)
        self.assertEqual(lines[0], "%d  Ada owes 100" % ada["id"])
        self.assertFalse(lines[1].endswith("owes 0"), lines)
        self.assertNotIn("owes", lines[1])

    def test_pay_prints_what_is_left(self):
        ada = new_member("Ada")
        member_owing(ada["id"], 100)
        self.assertEqual(run_cli("pay", str(ada["id"]), "30"),
                         (0, ["member %d owes 70" % ada["id"]]))

    def test_pay_prints_the_error_and_returns_1(self):
        ada = new_member("Ada")
        member_owing(ada["id"], 100)
        self.assertEqual(run_cli("pay", str(ada["id"]), "101"),
                         (1, ["that is more than the member owes"]))
        self.assertEqual(run_cli("pay", "999", "5"), (1, ["no such member"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "0"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "1.5"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(models.find_member(ada["id"]).owes, 100)

    def test_the_commands_have_help_text(self):
        self.assertTrue(cli.COMMANDS["fines"][1])
        self.assertTrue(cli.COMMANDS["pay"][1])


if __name__ == "__main__":
    unittest.main()
