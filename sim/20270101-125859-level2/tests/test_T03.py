"""Due dates, renewals and overdue loans."""

import io
import unittest
from datetime import date, timedelta

from shelf import cli, config, models, server


def add_book_and_member():
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    return book["id"], member["id"]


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

    def test_a_loan_without_on_is_lent_today(self):
        book_id, member_id = add_book_and_member()
        status, loan = lend(book_id, member_id)
        self.assertEqual(status, 201)
        today = date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + timedelta(days=config.LOAN_DAYS)).isoformat())
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_with_on_is_lent_that_day(self):
        book_id, member_id = add_book_and_member()
        status, loan = lend(book_id, member_id, "2027-01-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2027-01-01")
        self.assertEqual(loan["due"], "2027-01-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_loan_list_has_the_dates(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        status, loans = server.dispatch("GET", "/loans")
        self.assertEqual(status, 200)
        self.assertEqual(loans[0]["book_id"], book_id)
        self.assertEqual(loans[0]["due"], "2027-01-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_a_bad_on_is_400_and_lends_nothing(self):
        book_id, member_id = add_book_and_member()
        for bad in ["yesterday", "2027-1-1", "2027-02-30", "20270101", 5]:
            status, data = lend(book_id, member_id, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])

    def test_a_loan_is_due_loan_days_later_and_uses_the_setting(self):
        book_id, member_id = add_book_and_member()
        old = config.LOAN_DAYS
        config.LOAN_DAYS = 7
        try:
            _, loan = lend(book_id, member_id, "2027-01-01")
        finally:
            config.LOAN_DAYS = old
        self.assertEqual(loan["due"], "2027-01-08")


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["due"], "2027-01-29")
        self.assertEqual(loan["renewals"], 1)

    def test_renew_twice_then_no_renewals_left(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        self.assertEqual(models.find_loan(book_id).renewals, config.MAX_RENEWALS)

    def test_renew_a_book_that_is_not_out(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 1})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def lend_two(self):
        """Lend two books to one member: first is due 2027-01-24, second 2027-01-03."""
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        _, first = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, second = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        lend(first["id"], member["id"], "2027-01-10")
        lend(second["id"], member["id"], "2026-12-20")
        return first["id"], second["id"]

    def test_overdue_lists_the_late_loans_earliest_due_first(self):
        first, second = self.lend_two()
        status, late = server.dispatch("GET", "/loans/overdue?on=2027-01-10")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [second])
        self.assertEqual(late[0]["due"], "2027-01-03")
        self.assertEqual(late[0]["days_late"], 7)

    def test_overdue_order_and_days_late(self):
        first, second = self.lend_two()
        _, late = server.dispatch("GET", "/loans/overdue?on=2027-02-01")
        self.assertEqual([l["book_id"] for l in late], [second, first])
        self.assertEqual([l["days_late"] for l in late], [29, 8])

    def test_due_today_is_not_overdue(self):
        first, _ = self.lend_two()
        _, late = server.dispatch("GET", "/loans/overdue?on=2027-01-24")
        self.assertNotIn(first, [l["book_id"] for l in late])

    def test_overdue_defaults_to_today(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2020-01-01")
        _, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual([l["book_id"] for l in late], [book_id])
        self.assertEqual(late[0]["days_late"], (date.today() - date(2020, 1, 15)).days)

    def test_overdue_with_a_bad_date_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_the_late_loans(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")  # due 2027-01-15
        code, lines = run_cli("overdue", "2027-01-20")
        self.assertEqual(code, 0)
        self.assertIn("book %d  member %d  due 2027-01-15  5 days late" % (book_id, member_id), lines)

    def test_overdue_with_nothing_late(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        code, lines = run_cli("overdue", "2027-01-02")
        self.assertEqual(code, 0)
        self.assertIn("nothing is overdue", lines)

    def test_overdue_with_a_bad_date_returns_1(self):
        code, lines = run_cli("overdue", "tomorrow")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 0)
        self.assertIn("due 2027-01-29", lines)

    def test_renew_a_book_that_is_not_out_returns_1(self):
        code, lines = run_cli("renew", "1")
        self.assertEqual(code, 1)
        self.assertIn("the book is not out", lines)

    def test_renew_with_no_renewals_left_returns_1(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, "2027-01-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 1)
        self.assertIn("no renewals left", lines)

    def test_the_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(l.strip().startswith("overdue:") for l in lines))
        self.assertTrue(any(l.strip().startswith("renew:") for l in lines))


if __name__ == "__main__":
    unittest.main()
