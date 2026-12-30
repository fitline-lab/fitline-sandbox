"""Due dates, renewals and overdue loans."""

import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server

ON_ERROR = "on must be a date, YYYY-MM-DD"


class LoanTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, on=None, book=None):
        body = {"book_id": (book or self.book)["id"], "member_id": self.member["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/loans", body)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()


class TestLending(LoanTest):
    def test_a_loan_has_lent_due_and_renewals(self):
        status, loan = self.lend(on="2026-01-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-01-01")
        self.assertEqual(loan["due"], "2026-01-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_day_lent_is_today_by_default(self):
        _, loan = self.lend()
        self.assertEqual(loan["lent"], date.today().isoformat())
        due = date.today() + timedelta(days=config.LOAN_DAYS)
        self.assertEqual(loan["due"], due.isoformat())

    def test_a_bad_on_is_400_and_lends_nothing(self):
        for bad in ["2026-1-5", "01/02/2026", "2026-02-30", "", "tomorrow", 20260101]:
            status, data = self.lend(on=bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data["error"], ON_ERROR, bad)
        self.assertEqual(models.LOANS, [])

    def test_the_loan_lists_show_the_new_fields(self):
        self.lend(on="2026-01-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2026-01-01")
        self.assertEqual(loans[0]["due"], "2026-01-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_the_loan_length_is_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, loan = self.lend(on="2026-01-01")
        self.assertEqual(loan["due"], "2026-01-08")


class TestRenewal(LoanTest):
    def test_a_renewal_moves_the_due_day_on(self):
        self.lend(on="2026-01-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-01-29")
        self.assertEqual(loan["lent"], "2026-01-01")
        self.assertEqual(loan["renewals"], 1)

    def test_a_book_that_is_not_out_cannot_be_renewed(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual((status, data["error"]), (404, "the book is not out"))

    def test_no_renewals_left_after_max_renewals(self):
        self.lend(on="2026-01-01")
        body = {"book_id": self.book["id"]}
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", body)[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual((status, data["error"]), (409, "no renewals left"))
        self.assertEqual(models.LOANS[0].renewals, config.MAX_RENEWALS)

    def test_the_renewal_count_is_read_when_used(self):
        self.lend(on="2026-01-01")
        body = {"book_id": self.book["id"]}
        with mock.patch.object(config, "MAX_RENEWALS", 0):
            status, _ = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual(status, 409)

    def test_renewing_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual((status, data["error"]), (400, "book_id is needed"))


class TestOverdue(LoanTest):
    def test_overdue_loans_come_earliest_due_first_with_days_late(self):
        _, second = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        self.lend(on="2026-01-01")  # due 2026-01-15
        self.lend(on="2025-12-01", book=second)  # due 2025-12-15
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-02-01")
        self.assertEqual(status, 200)
        self.assertEqual([l["due"] for l in late], ["2025-12-15", "2026-01-15"])
        self.assertEqual([l["days_late"] for l in late], [48, 17])
        self.assertEqual(late[0]["book_id"], second["id"])
        self.assertEqual(late[0]["member_id"], self.member["id"])

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        self.lend(on="2026-01-18")  # due 2026-02-01
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-02-01")
        self.assertEqual(late, [])
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-02-02")
        self.assertEqual([l["days_late"] for l in late], [1])

    def test_overdue_is_on_today_by_default(self):
        long_ago = (date.today() - timedelta(days=40)).isoformat()
        self.lend(on=long_ago)
        _, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0]["days_late"], 40 - config.LOAN_DAYS)

    def test_a_bad_on_for_overdue_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual((status, data["error"]), (400, ON_ERROR))


class TestCommands(LoanTest):
    def test_overdue_prints_each_overdue_loan(self):
        self.lend(on="2026-01-01")
        code, lines = self.run_cli("overdue", "2026-02-01")
        self.assertEqual(code, 0)
        self.assertIn(
            "book %d  member %d  due 2026-01-15  17 days late" % (self.book["id"], self.member["id"]),
            lines,
        )

    def test_overdue_says_when_nothing_is_overdue(self):
        self.lend(on="2026-01-01")
        code, lines = self.run_cli("overdue", "2026-01-02")
        self.assertEqual((code, lines), (0, ["nothing is overdue"]))

    def test_overdue_with_a_bad_date_returns_1(self):
        code, lines = self.run_cli("overdue", "yesterday")
        self.assertEqual(code, 1)
        self.assertEqual(lines, [ON_ERROR])

    def test_renew_prints_the_new_due_day(self):
        self.lend(on="2026-01-01")
        code, lines = self.run_cli("renew", str(self.book["id"]))
        self.assertEqual((code, lines), (0, ["due 2026-01-29"]))

    def test_renew_a_book_that_is_not_out_returns_1(self):
        code, lines = self.run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is not out", lines)

    def test_renew_with_no_renewals_left_returns_1(self):
        self.lend(on="2026-01-01")
        for _ in range(config.MAX_RENEWALS):
            self.run_cli("renew", str(self.book["id"]))
        code, lines = self.run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("no renewals left", lines)

    def test_the_help_lists_the_new_commands(self):
        code, lines = self.run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(l.strip().startswith("overdue:") for l in lines))
        self.assertTrue(any(l.strip().startswith("renew:") for l in lines))


if __name__ == "__main__":
    unittest.main()
