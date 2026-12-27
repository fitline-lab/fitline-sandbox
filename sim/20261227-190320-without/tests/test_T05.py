import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class FinesTestCase(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})

    def lend(self, book_id, member_id, on):
        return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id,
                                                  "on": on})

    def give_back(self, book_id, **extra):
        body = {"book_id": book_id}
        body.update(extra)
        return server.dispatch("POST", "/returns", body)

    def member_of(self, member_id):
        _, members = server.dispatch("GET", "/members")
        return next(m for m in members if m["id"] == member_id)


class TestReturnFines(FinesTestCase):
    def test_a_return_on_time_costs_nothing(self):
        self.lend(self.book["id"], self.member["id"], "2026-12-01")
        status, loan = self.give_back(self.book["id"], on="2026-12-15")
        self.assertEqual(status, 200)
        self.assertEqual(loan["fine"], 0)
        self.assertEqual(self.member_of(self.member["id"])["owes"], 0)

    def test_a_late_return_costs_a_fine_per_day(self):
        self.lend(self.book["id"], self.member["id"], "2026-12-01")
        status, loan = self.give_back(self.book["id"], on="2026-12-18")
        self.assertEqual(status, 200)
        self.assertEqual(loan["book_id"], self.book["id"])
        self.assertEqual(loan["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(self.member_of(self.member["id"])["owes"], 3 * config.FINE_PER_DAY)

    def test_the_fine_is_capped_at_the_maximum(self):
        self.lend(self.book["id"], self.member["id"], "2026-01-01")
        _, loan = self.give_back(self.book["id"], on="2026-12-27")
        self.assertEqual(loan["fine"], config.MAX_FINE)
        self.assertEqual(self.member_of(self.member["id"])["owes"], config.MAX_FINE)

    def test_the_fine_follows_the_settings(self):
        self.lend(self.book["id"], self.member["id"], "2026-12-01")
        with mock.patch.object(config, "FINE_PER_DAY", 100), \
                mock.patch.object(config, "MAX_FINE", 150):
            _, loan = self.give_back(self.book["id"], on="2026-12-18")
        self.assertEqual(loan["fine"], 150)

    def test_the_day_defaults_to_today(self):
        self.lend(self.book["id"], self.member["id"], "2020-01-01")
        status, loan = self.give_back(self.book["id"])
        self.assertEqual(status, 200)
        self.assertEqual(loan["fine"], config.MAX_FINE)

    def test_a_bad_on_is_refused_and_the_book_stays_lent(self):
        self.lend(self.book["id"], self.member["id"], "2026-12-01")
        for bad in ["2026-02-30", "27/12/2026", ""]:
            with self.subTest(on=bad):
                self.assertEqual(self.give_back(self.book["id"], on=bad),
                                 (400, {"error": "on must be a date, YYYY-MM-DD"}))
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual([l["book_id"] for l in loans], [self.book["id"]])
        self.assertEqual(self.member_of(self.member["id"])["owes"], 0)

    def test_a_new_member_owes_nothing(self):
        self.assertEqual(self.member["owes"], 0)


class TestPayments(FinesTestCase):
    def setUp(self):
        super().setUp()
        self.lend(self.book["id"], self.member["id"], "2026-12-01")
        self.give_back(self.book["id"], on="2026-12-18")  # owes 75

    def pay(self, **body):
        return server.dispatch("POST", "/payments", body)

    def test_a_payment_takes_off_what_is_owed(self):
        status, member = self.pay(member_id=self.member["id"], amount=25)
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], self.member["id"])
        self.assertEqual(member["owes"], 50)
        self.assertEqual(self.member_of(self.member["id"])["owes"], 50)

    def test_paying_the_rest_clears_the_debt(self):
        self.assertEqual(self.pay(member_id=self.member["id"], amount=75)[1]["owes"], 0)
        _, fines = server.dispatch("GET", "/fines")
        self.assertEqual(fines, [])

    def test_no_such_member(self):
        self.assertEqual(self.pay(member_id=99, amount=1),
                         (404, {"error": "no such member"}))

    def test_the_amount_must_be_a_whole_number_above_0(self):
        for bad in [0, -5, 2.5, "10", None, True]:
            with self.subTest(amount=bad):
                self.assertEqual(self.pay(member_id=self.member["id"], amount=bad),
                                 (400, {"error": "amount must be a whole number above 0"}))
        self.assertEqual(self.member_of(self.member["id"])["owes"], 75)

    def test_paying_more_than_is_owed_is_refused(self):
        self.assertEqual(self.pay(member_id=self.member["id"], amount=76),
                         (400, {"error": "that is more than the member owes"}))
        self.assertEqual(self.member_of(self.member["id"])["owes"], 75)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = models.add_member("Ada")
        self.ben = models.add_member("Ben")
        self.cy = models.add_member("Cy")
        self.ada.owes = 100
        self.ben.owes = 300
        self.cy.owes = 100

    def test_fines_lists_the_members_who_owe_most_first(self):
        status, fines = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual([(f["member_id"], f["name"], f["owes"]) for f in fines],
                         [(2, "Ben", 300), (1, "Ada", 100), (3, "Cy", 100)])

    def test_members_who_owe_nothing_are_not_listed(self):
        self.ben.owes = 0
        _, fines = server.dispatch("GET", "/fines")
        self.assertEqual([f["member_id"] for f in fines], [1, 3])

    def test_members_show_what_they_owe(self):
        _, members = server.dispatch("GET", "/members")
        self.assertEqual([m["owes"] for m in members], [100, 300, 100])


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = models.add_member("Ada")
        self.ben = models.add_member("Ben")
        self.ada.owes = 100
        self.ben.owes = 300

    def test_fines_prints_the_owing_members_most_first(self):
        self.assertEqual(run_cli("fines"),
                         (0, ["2  Ben  300", "1  Ada  100"]))

    def test_fines_says_when_nobody_owes(self):
        self.ada.owes = 0
        self.ben.owes = 0
        self.assertEqual(run_cli("fines"), (0, ["no fines"]))

    def test_members_marks_who_owes_something(self):
        code, lines = run_cli("members")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].endswith(" owes 100"))
        self.assertTrue(lines[1].endswith(" owes 300"))
        models.add_member("Cy")
        _, lines = run_cli("members")
        self.assertNotIn(" owes", lines[2])

    def test_pay_prints_what_is_left(self):
        self.assertEqual(run_cli("pay", "1", "40"), (0, ["member 1 owes 60"]))
        self.assertEqual(self.ada.owes, 60)

    def test_pay_prints_the_message_of_the_payment_route(self):
        self.assertEqual(run_cli("pay", "9", "1"), (1, ["no such member"]))
        self.assertEqual(run_cli("pay", "1", "x"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", "1", "0"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", "1", "101"),
                         (1, ["that is more than the member owes"]))
        self.assertEqual(self.ada.owes, 100)

    def test_pay_needs_a_member_and_an_amount(self):
        code, lines = run_cli("pay", "1")
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("usage: pay"))

    def test_the_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("fines:") for line in lines))
        self.assertTrue(any(line.strip().startswith("pay:") for line in lines))


if __name__ == "__main__":
    unittest.main()
