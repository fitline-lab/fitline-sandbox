import io
import unittest
from datetime import date

from shelf import cli, config, models, server


def lend(book_id, member_id, on=None):
    body = {"book_id": book_id, "member_id": member_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/loans", body)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]

    def test_a_loan_on_a_day_is_due_after_loan_days(self):
        status, loan = lend(self.book["id"], self.member["id"], "2026-12-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-12-01")
        self.assertEqual(loan["due"], "2026-12-15")
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_is_lent_today_by_default(self):
        status, loan = lend(self.book["id"], self.member["id"])
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], date.today().isoformat())

    def test_a_bad_day_is_refused_and_nothing_changes(self):
        for bad in ["2026-02-30", "2026-1-5", "26-01-05", "tomorrow", "", 20261201]:
            status, data = lend(self.book["id"], self.member["id"], bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])

    def test_loans_list_shows_the_dates(self):
        lend(self.book["id"], self.member["id"], "2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_changing_loan_days_changes_the_due_day(self):
        old = config.LOAN_DAYS
        config.LOAN_DAYS = 7
        try:
            _, loan = lend(self.book["id"], self.member["id"], "2026-12-01")
        finally:
            config.LOAN_DAYS = old
        self.assertEqual(loan["due"], "2026-12-08")


class TestRenewals(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        lend(self.book["id"], self.member["id"], "2026-12-01")

    def renew(self, book_id=None):
        if book_id is None:
            book_id = self.book["id"]
        return server.dispatch("POST", "/loans/renew", {"book_id": book_id})

    def test_a_renewal_moves_the_due_day_and_counts(self):
        status, loan = self.renew()
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-12-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["book_id"], self.book["id"])

    def test_renewals_stop_at_max_renewals(self):
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(self.renew()[0], 200)
        self.assertEqual(self.renew(), (409, {"error": "no renewals left"}))
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["renewals"], config.MAX_RENEWALS)

    def test_a_book_not_out_cannot_be_renewed(self):
        self.assertEqual(self.renew(999), (404, {"error": "the book is not out"}))

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.bob = server.dispatch("POST", "/members", {"name": "Bob"})[1]
        self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]
        self.ubik = server.dispatch("POST", "/books", {"title": "Ubik", "author": "Dick"})[1]

    def test_overdue_loans_come_earliest_due_first_with_days_late(self):
        lend(self.dune["id"], self.ada["id"], "2026-11-20")   # due 2026-12-04
        lend(self.emma["id"], self.bob["id"], "2026-11-01")   # due 2026-11-15
        lend(self.ubik["id"], self.ada["id"], "2026-12-20")   # due 2027-01-03, not overdue
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-12-10")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [self.emma["id"], self.dune["id"]])
        self.assertEqual(late[0]["due"], "2026-11-15")
        self.assertEqual(late[0]["days_late"], 25)
        self.assertEqual(late[1]["days_late"], 6)
        self.assertEqual(late[1]["member_id"], self.ada["id"])

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        lend(self.dune["id"], self.ada["id"], "2026-12-01")   # due 2026-12-15
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-12-15")[1], [])
        self.assertEqual(len(server.dispatch("GET", "/loans/overdue?on=2026-12-16")[1]), 1)

    def test_overdue_defaults_to_today(self):
        lend(self.dune["id"], self.ada["id"], "2000-01-01")
        status, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        self.assertEqual(late[0]["book_id"], self.dune["id"])
        self.assertEqual(late[0]["days_late"], (date.today() - date(2000, 1, 15)).days)

    def test_a_bad_on_in_the_query_is_400(self):
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=yesterday"),
                         (400, {"error": "on must be a date, YYYY-MM-DD"}))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]

    def test_overdue_prints_each_overdue_loan(self):
        lend(self.dune["id"], self.ada["id"], "2026-11-01")   # due 2026-11-15
        lend(self.emma["id"], self.ada["id"], "2026-11-20")   # due 2026-12-04
        code, lines = run_cli("overdue", "2026-12-10")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "book %d  member %d  due 2026-11-15  25 days late" % (self.dune["id"], self.ada["id"]),
            "book %d  member %d  due 2026-12-04  6 days late" % (self.emma["id"], self.ada["id"]),
        ])

    def test_overdue_says_when_nothing_is_overdue(self):
        lend(self.dune["id"], self.ada["id"], "2026-12-01")
        self.assertEqual(run_cli("overdue", "2026-12-02"), (0, ["nothing is overdue"]))

    def test_overdue_refuses_a_bad_date(self):
        self.assertEqual(run_cli("overdue", "2026-13-01"), (1, ["on must be a date, YYYY-MM-DD"]))

    def test_renew_prints_the_new_due_day(self):
        lend(self.dune["id"], self.ada["id"], "2026-12-01")
        self.assertEqual(run_cli("renew", str(self.dune["id"])), (0, ["due 2026-12-29"]))

    def test_renew_refuses_when_not_out_or_out_of_renewals(self):
        self.assertEqual(run_cli("renew", str(self.emma["id"])), (1, ["the book is not out"]))
        lend(self.dune["id"], self.ada["id"], "2026-12-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.dune["id"]))
        self.assertEqual(run_cli("renew", str(self.dune["id"])), (1, ["no renewals left"]))

    def test_the_help_lists_the_new_commands(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("overdue", text)
        self.assertIn("renew", text)


if __name__ == "__main__":
    unittest.main()
