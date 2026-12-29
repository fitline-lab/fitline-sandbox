"""Due dates, renewals and overdue loans."""

import contextlib
import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class LoanTestCase(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.book2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, book, on=None):
        body = {"book_id": book["id"], "member_id": self.member["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/loans", body)


class TestLending(LoanTestCase):
    def test_a_new_loan_is_due_loan_days_after_today(self):
        status, loan = self.lend(self.book)
        self.assertEqual(status, 201)
        today = date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + timedelta(days=config.LOAN_DAYS)).isoformat())
        self.assertEqual(loan["renewals"], 0)

    def test_on_sets_the_day_lent(self):
        status, loan = self.lend(self.book, on="2026-03-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        for bad in ["2026-02-30", "01-03-2026", "2026-3-1", "tomorrow", 20260301, "2026-03-01x"]:
            status, data = self.lend(self.book, on=bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])

    def test_loans_list_has_the_dates(self):
        self.lend(self.book, on="2026-03-01")
        status, loans = server.dispatch("GET", "/loans")
        self.assertEqual(status, 200)
        self.assertEqual(loans[0]["book_id"], self.book["id"])
        self.assertEqual(loans[0]["lent"], "2026-03-01")
        self.assertEqual(loans[0]["due"], "2026-03-15")
        self.assertEqual(loans[0]["renewals"], 0)


class TestRenew(LoanTestCase):
    def test_renew_moves_the_due_day_and_counts(self):
        self.lend(self.book, on="2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-03-01")

    def test_renew_stops_at_max_renewals(self):
        self.lend(self.book, on="2026-03-01")
        body = {"book_id": self.book["id"]}
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", body)[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        self.assertEqual(models.LOANS[0].renewals, config.MAX_RENEWALS)

    def test_renew_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book2["id"]})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_without_book_id_is_400(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)

    def test_settings_are_read_when_used(self):
        self.lend(self.book, on="2026-03-01")
        with mock.patch.object(config, "LOAN_DAYS", 7), mock.patch.object(config, "MAX_RENEWALS", 1):
            _, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
            self.assertEqual(loan["due"], "2026-03-22")
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})[0], 409)


class TestOverdue(LoanTestCase):
    def test_lists_overdue_loans_earliest_due_first(self):
        self.lend(self.book, on="2026-01-01")    # due 2026-01-15
        self.lend(self.book2, on="2025-12-01")   # due 2025-12-15
        status, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        self.assertEqual([l["due"] for l in late], ["2025-12-15", "2026-01-15"])

    def test_days_late_counts_from_the_due_day(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0]["days_late"], 5)
        self.assertEqual(late[0]["book_id"], self.book["id"])

    def test_due_day_itself_is_not_overdue(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-15")
        self.assertEqual(late, [])

    def test_on_defaults_to_today(self):
        self.lend(self.book, on="2000-01-01")
        _, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0]["days_late"], (date.today() - date(2000, 1, 15)).days)

    def test_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommands(LoanTestCase):
    def test_overdue_prints_each_loan(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        code, lines = run_cli("overdue", "2026-03-18")
        self.assertEqual(code, 0)
        self.assertIn(
            "book %d  member %d  due 2026-03-15  3 days late" % (self.book["id"], self.member["id"]),
            lines,
        )

    def test_overdue_with_nothing_late(self):
        code, lines = run_cli("overdue", "2026-03-18")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_with_a_bad_date(self):
        code, lines = run_cli("overdue", "2026-13-01")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        self.lend(self.book, on="2026-03-01")
        code, lines = run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-03-29"])

    def test_renew_a_book_not_out(self):
        code, lines = run_cli("renew", str(self.book2["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_with_no_renewals_left(self):
        self.lend(self.book, on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.book["id"]))
        code, lines = run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("overdue", text)
        self.assertIn("renew", text)


if __name__ == "__main__":
    unittest.main()
