import io
import unittest
from datetime import date, timedelta

from shelf import cli, config, models, server


class TestFinesForLateReturns(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.lent = date(2026, 1, 1)
        self.due = self.lent + timedelta(days=config.LOAN_DAYS)
        server.dispatch("POST", "/loans", {
            "book_id": self.book["id"], "member_id": self.member["id"],
            "on": self.lent.isoformat(),
        })

    def give_back(self, on=None, book_id=None):
        body = {"book_id": self.book["id"] if book_id is None else book_id}
        if on is not None:
            body["on"] = on.isoformat()
        return server.dispatch("POST", "/returns", body)

    def owes(self, member_id=None):
        member_id = self.member["id"] if member_id is None else member_id
        return next(m["owes"] for m in server.dispatch("GET", "/members")[1]
                    if m["id"] == member_id)

    def test_new_member_owes_nothing(self):
        other = server.dispatch("POST", "/members", {"name": "Bob"})[1]
        self.assertEqual(other["owes"], 0)
        self.assertEqual(self.owes(other["id"]), 0)

    def test_return_on_due_day_or_before_is_not_late(self):
        status, data = self.give_back(on=self.due)
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(self.owes(), 0)

    def test_late_return_costs_a_fine_per_day(self):
        status, data = self.give_back(on=self.due + timedelta(days=3))
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(self.owes(), 3 * config.FINE_PER_DAY)

    def test_fine_is_capped(self):
        status, data = self.give_back(on=self.due + timedelta(days=400))
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(self.owes(), config.MAX_FINE)

    def test_fine_settings_are_read_when_used(self):
        old = config.FINE_PER_DAY, config.MAX_FINE
        config.FINE_PER_DAY, config.MAX_FINE = 10, 15
        try:
            data = self.give_back(on=self.due + timedelta(days=5))[1]
            self.assertEqual(data["fine"], 15)
        finally:
            config.FINE_PER_DAY, config.MAX_FINE = old

    def test_bad_return_date_keeps_the_book_out(self):
        status, data = server.dispatch("POST", "/returns", {
            "book_id": self.book["id"], "on": "2026-13-01",
        })
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertTrue(models.is_out(self.book["id"]))

    def test_return_without_a_loan_is_404(self):
        self.assertEqual(self.give_back(book_id=99)[0], 404)

    def test_payment_reduces_what_is_owed(self):
        self.give_back(on=self.due + timedelta(days=4))
        status, data = server.dispatch("POST", "/payments", {
            "member_id": self.member["id"], "amount": 30,
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member["id"])
        self.assertEqual(data["owes"], 4 * config.FINE_PER_DAY - 30)
        self.assertEqual(self.owes(), 4 * config.FINE_PER_DAY - 30)

    def test_payment_errors(self):
        self.give_back(on=self.due + timedelta(days=1))
        pay = lambda body: server.dispatch("POST", "/payments", body)
        self.assertEqual(pay({"member_id": 99, "amount": 5}),
                         (404, {"error": "no such member"}))
        for amount in (0, -5, "5", 1.5, True, None):
            self.assertEqual(pay({"member_id": self.member["id"], "amount": amount}),
                             (400, {"error": "amount must be a whole number above 0"}))
        self.assertEqual(pay({"member_id": self.member["id"], "amount": 26}),
                         (400, {"error": "that is more than the member owes"}))
        self.assertEqual(self.owes(), config.FINE_PER_DAY)

    def late_return(self, member_id, days):
        """Lend a new book to the member on the test's lent day and return it days late."""
        book = server.dispatch("POST", "/books", {"title": "Book %d" % days,
                                                  "author": "Author"})[1]
        server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": member_id,
            "on": self.lent.isoformat()})
        return server.dispatch("POST", "/returns", {
            "book_id": book["id"], "on": (self.due + timedelta(days=days)).isoformat(),
        })

    def test_fines_list_most_first_then_by_id(self):
        ada = self.member["id"]
        bob = server.dispatch("POST", "/members", {"name": "Bob"})[1]["id"]
        cy = server.dispatch("POST", "/members", {"name": "Cy"})[1]["id"]
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))
        self.late_return(cy, 1)  # 25
        self.late_return(bob, 1)  # 25: equal to Cy, so by id: Bob before Cy
        self.late_return(ada, 2)  # 50: the most, so first
        self.assertEqual(server.dispatch("GET", "/fines")[1], [
            {"member_id": ada, "name": "Ada", "owes": 50},
            {"member_id": bob, "name": "Bob", "owes": 25},
            {"member_id": cy, "name": "Cy", "owes": 25},
        ])

    def test_fines_drop_members_who_have_paid_everything(self):
        ada = self.member["id"]
        self.late_return(ada, 2)
        server.dispatch("POST", "/payments", {"member_id": ada, "amount": 50})
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_cli_fines_and_pay(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["fines"], out), 0)
        self.assertEqual(out.getvalue(), "no fines\n")

        self.give_back(on=self.due + timedelta(days=2))
        out = io.StringIO()
        self.assertEqual(cli.main(["fines"], out), 0)
        self.assertEqual(out.getvalue(), "%d  Ada  50\n" % self.member["id"])

        out = io.StringIO()
        self.assertEqual(cli.main(["pay", str(self.member["id"]), "20"], out), 0)
        self.assertEqual(out.getvalue(), "member %d owes 30\n" % self.member["id"])

        out = io.StringIO()
        self.assertEqual(cli.main(["pay", str(self.member["id"]), "99"], out), 1)
        self.assertEqual(out.getvalue(), "that is more than the member owes\n")

        out = io.StringIO()
        self.assertEqual(cli.main(["pay", "99", "1"], out), 1)
        self.assertEqual(out.getvalue(), "no such member\n")

        out = io.StringIO()
        self.assertEqual(cli.main(["pay", str(self.member["id"]), "x"], out), 1)
        self.assertEqual(out.getvalue(), "amount must be a whole number above 0\n")

    def test_cli_members_line_shows_what_is_owed(self):
        out = io.StringIO()
        cli.main(["members"], out)
        self.assertTrue(out.getvalue().splitlines()[0].endswith("Ada"))
        self.give_back(on=self.due + timedelta(days=2))
        out = io.StringIO()
        cli.main(["members"], out)
        self.assertTrue(out.getvalue().splitlines()[0].endswith(" owes 50"))

    def test_pay_is_a_registered_command_with_help(self):
        self.assertIn("pay", cli.COMMANDS)
        self.assertIn("fines", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["pay"][1])
        self.assertTrue(cli.COMMANDS["fines"][1])


if __name__ == "__main__":
    unittest.main()
