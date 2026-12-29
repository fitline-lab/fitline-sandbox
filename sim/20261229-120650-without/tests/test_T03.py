import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def lend_one(on=None):
    """Add a book and a member, lend the book, and return the loan's book id."""
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    body = {"book_id": book["id"], "member_id": member["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"]


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_has_lent_due_and_renewals(self):
        book_id = lend_one(on="2027-01-10")
        loan = server.dispatch("GET", "/loans")[1][0]
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["lent"], "2027-01-10")
        self.assertEqual(loan["due"], "2027-01-24")
        self.assertEqual(loan["renewals"], 0)

    def test_lent_is_today_by_default(self):
        lend_one()
        loan = server.dispatch("GET", "/loans")[1][0]
        self.assertEqual(loan["lent"], date.today().isoformat())
        due = date.today() + timedelta(days=config.LOAN_DAYS)
        self.assertEqual(loan["due"], due.isoformat())

    def test_on_that_is_not_a_date_is_refused_and_nothing_changes(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        body = {"book_id": book["id"], "member_id": member["id"]}
        for bad in ["2027-1-5", "10/01/2027", "2027-02-30", "tomorrow", 20270110, ""]:
            status, data = server.dispatch("POST", "/loans", dict(body, on=bad))
            self.assertEqual(status, 400)
            self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertEqual(models.LOANS, [])

    def test_a_loan_is_renewed(self):
        book_id = lend_one(on="2027-01-10")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2027-02-07")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2027-01-10")

    def test_renewals_run_out(self):
        book_id = lend_one(on="2027-01-10")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        self.assertEqual(models.LOANS[0].renewals, config.MAX_RENEWALS)

    def test_renewing_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renewing_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "book_id is needed")

    def test_the_renewal_limit_and_length_are_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7), \
                mock.patch.object(config, "MAX_RENEWALS", 1):
            book_id = lend_one(on="2027-01-10")
            self.assertEqual(server.dispatch("GET", "/loans")[1][0]["due"], "2027-01-17")
            status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
            self.assertEqual(loan["due"], "2027-01-24")
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 409)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_loans_come_earliest_due_first_with_days_late(self):
        late_book = lend_one(on="2027-01-01")   # due 2027-01-15
        lend_one(on="2027-01-20")               # due 2027-02-03, not overdue on 01-30
        earlier = lend_one(on="2026-12-20")     # due 2027-01-03
        status, data = server.dispatch("GET", "/loans/overdue?on=2027-01-30")
        self.assertEqual(status, 200)
        self.assertEqual([item["book_id"] for item in data], [earlier, late_book])
        self.assertEqual(data[0]["due"], "2027-01-03")
        self.assertEqual(data[0]["days_late"], 27)
        self.assertEqual(data[1]["days_late"], 15)
        self.assertEqual(data[1]["renewals"], 0)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        lend_one(on="2027-01-01")  # due 2027-01-15
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2027-01-15")[1], [])

    def test_overdue_defaults_to_today(self):
        lend_one(on="2000-01-01")
        status, data = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        self.assertEqual(len(data), 1)

    def test_overdue_refuses_a_bad_date(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=yesterday")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_overdue_lists_the_late_loans(self):
        book_id = lend_one(on="2027-01-01")
        code, text = self.run_cli("overdue", "2027-01-20")
        self.assertEqual(code, 0)
        self.assertIn("book %d  member 1  due 2027-01-15  5 days late" % book_id, text.splitlines())

    def test_overdue_says_when_nothing_is_late(self):
        lend_one(on="2027-01-01")
        self.assertEqual(self.run_cli("overdue", "2027-01-02"), (0, "nothing is overdue\n"))

    def test_overdue_refuses_a_bad_date(self):
        code, text = self.run_cli("overdue", "2027-13-01")
        self.assertEqual(code, 1)
        self.assertEqual(text, "on must be a date, YYYY-MM-DD\n")

    def test_renew_prints_the_new_due_day(self):
        book_id = lend_one(on="2027-01-01")
        self.assertEqual(self.run_cli("renew", str(book_id)), (0, "due 2027-01-29\n"))

    def test_renew_fails_when_the_book_is_not_out(self):
        self.assertEqual(self.run_cli("renew", "42"), (1, "the book is not out\n"))

    def test_renew_fails_when_no_renewals_are_left(self):
        book_id = lend_one(on="2027-01-01")
        for _ in range(config.MAX_RENEWALS):
            self.run_cli("renew", str(book_id))
        self.assertEqual(self.run_cli("renew", str(book_id)), (1, "no renewals left\n"))

    def test_each_new_command_has_help(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("  overdue: ", text)
        self.assertIn("  renew: ", text)


if __name__ == "__main__":
    unittest.main()
