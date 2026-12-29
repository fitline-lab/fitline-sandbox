"""Due dates, renewals and overdue loans."""

import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


DATE_MESSAGE = "on must be a date, YYYY-MM-DD"


def lend_one(on=None):
    """Add a book and a member, lend the book; return (book_id, member_id)."""
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    body = {"book_id": book["id"], "member_id": member["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"], member["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_has_lent_due_and_renewals(self):
        book_id, member_id = lend_one(on="2026-03-01")
        status, loans = server.dispatch("GET", "/loans")
        self.assertEqual(status, 200)
        self.assertEqual(len(loans), 1)
        loan = loans[0]
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["member_id"], member_id)
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_due_day_follows_the_setting(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            lend_one(on="2026-03-01")
        self.assertEqual(models.LOANS[0].due, "2026-03-08")

    def test_lent_is_today_by_default(self):
        with mock.patch.object(models, "today", lambda: datetime.date(2026, 5, 20)):
            lend_one()
        loan = models.LOANS[0]
        self.assertEqual(loan.lent, "2026-05-20")
        self.assertEqual(loan.due, "2026-06-03")

    def test_the_due_day_crosses_a_month_and_a_leap_day(self):
        lend_one(on="2028-02-20")
        self.assertEqual(models.LOANS[0].due, "2028-03-05")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        for bad in ["2026-02-30", "2026-1-5", "26-01-05", "yesterday", "", 20260105, "2026-01-05T00"]:
            status, data = server.dispatch(
                "POST", "/loans",
                {"book_id": book["id"], "member_id": member["id"], "on": bad},
            )
            self.assertEqual(status, 400, bad)
            self.assertEqual(data["error"], DATE_MESSAGE, bad)
        self.assertEqual(models.LOANS, [])

    def test_a_valid_on_is_accepted_at_the_edges(self):
        lend_one(on="2026-12-31")
        self.assertEqual(models.LOANS[0].due, "2027-01-14")


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_renewal_moves_the_due_day_and_counts(self):
        book_id, _ = lend_one(on="2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(models.LOANS[0].lent, "2026-03-01")

    def test_renewals_stop_at_the_setting(self):
        book_id, _ = lend_one(on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        self.assertEqual(models.LOANS[0].renewals, config.MAX_RENEWALS)

    def test_a_renewal_of_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_a_renewal_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def make_loans(self):
        # Three loans: due 03-15 (book 1), due 03-10 (book 2), due 03-30 (book 3).
        for on in ["2026-03-01", "2026-02-24", "2026-03-16"]:
            _, book = server.dispatch("POST", "/books", {"title": "B", "author": "A"})
            _, member = server.dispatch("POST", "/members", {"name": "M"})
            server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": on})

    def test_overdue_lists_the_late_loans_earliest_due_first(self):
        self.make_loans()
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(status, 200)
        self.assertEqual([item["book_id"] for item in data], [2, 1])
        self.assertEqual(data[0]["due"], "2026-03-10")
        self.assertEqual(data[0]["days_late"], 10)
        self.assertEqual(data[1]["days_late"], 5)
        self.assertEqual(data[1]["member_id"], 1)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        self.make_loans()
        _, data = server.dispatch("GET", "/loans/overdue?on=2026-03-15")
        self.assertEqual([item["book_id"] for item in data], [2])

    def test_overdue_is_empty_when_nothing_is_late(self):
        self.make_loans()
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-01-01"), (200, []))

    def test_overdue_uses_today_by_default(self):
        self.make_loans()
        with mock.patch.object(models, "today", lambda: datetime.date(2026, 3, 20)):
            _, data = server.dispatch("GET", "/loans/overdue")
        self.assertEqual([item["book_id"] for item in data], [2, 1])

    def test_overdue_with_a_bad_date_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=20-03-2026")
        self.assertEqual((status, data), (400, {"error": DATE_MESSAGE}))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        lend_one(on="2026-03-01")
        code, lines = run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book 1  member 1  due 2026-03-15  5 days late"])

    def test_overdue_says_when_nothing_is_late(self):
        lend_one(on="2026-03-01")
        code, lines = run_cli("overdue", "2026-03-10")
        self.assertEqual((code, lines), (0, ["nothing is overdue"]))

    def test_overdue_with_a_bad_date_returns_1(self):
        code, lines = run_cli("overdue", "March")
        self.assertEqual(code, 1)
        self.assertEqual(lines, [DATE_MESSAGE])

    def test_overdue_defaults_to_today(self):
        lend_one(on="2026-03-01")
        with mock.patch.object(models, "today", lambda: datetime.date(2026, 4, 1)):
            code, lines = run_cli("overdue")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book 1  member 1  due 2026-03-15  17 days late"])

    def test_renew_prints_the_new_due_day(self):
        lend_one(on="2026-03-01")
        code, lines = run_cli("renew", "1")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-03-29"])

    def test_renew_fails_when_the_book_is_not_out(self):
        code, lines = run_cli("renew", "7")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_fails_when_no_renewals_are_left(self):
        lend_one(on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", "1")
        code, lines = run_cli("renew", "1")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))


if __name__ == "__main__":
    unittest.main()
