"""Due dates, renewals and overdue loans."""

import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class LoanSetUp(unittest.TestCase):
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


class TestLending(LoanSetUp):
    def test_a_loan_has_its_lent_and_due_days(self):
        status, loan = self.lend(self.book, on="2026-03-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")
        self.assertEqual(loan["renewals"], 0)

    def test_lent_is_today_by_default(self):
        _, loan = self.lend(self.book)
        today = datetime.date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + datetime.timedelta(days=config.LOAN_DAYS)).isoformat())

    def test_loan_days_is_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, loan = self.lend(self.book, on="2026-03-01")
        self.assertEqual(loan["due"], "2026-03-08")

    def test_get_loans_shows_the_dates(self):
        self.lend(self.book, on="2026-03-01")
        status, loans = server.dispatch("GET", "/loans")
        self.assertEqual(status, 200)
        self.assertEqual(loans[0]["lent"], "2026-03-01")
        self.assertEqual(loans[0]["due"], "2026-03-15")
        self.assertEqual(loans[0]["renewals"], 0)
        self.assertEqual(loans[0]["book_id"], self.book["id"])

    def test_a_bad_on_is_refused_and_changes_nothing(self):
        for bad in ["2026-02-30", "2026-1-5", "05/01/2026", "tomorrow", "", 20260105, "2026-03-01T00:00"]:
            with self.subTest(on=bad):
                status, data = self.lend(self.book, on=bad)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
                self.assertEqual(server.dispatch("GET", "/loans"), (200, []))


class TestRenewal(LoanSetUp):
    def test_renew_moves_the_due_day_and_counts(self):
        self.lend(self.book, on="2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["book_id"], self.book["id"])
        self.assertEqual(loan["lent"], "2026-03-01")

    def test_no_renewals_left_after_max(self):
        self.lend(self.book, on="2026-03-01")
        body = {"book_id": self.book["id"]}
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", body)[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})

    def test_a_book_not_out_cannot_be_renewed(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book2["id"]})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)

    def test_max_renewals_is_read_when_used(self):
        self.lend(self.book, on="2026-03-01")
        with mock.patch.object(config, "MAX_RENEWALS", 0):
            status, _ = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual(status, 409)


class TestOverdue(LoanSetUp):
    def test_lists_loans_due_before_the_day_earliest_first(self):
        self.lend(self.book, on="2026-03-01")   # due 2026-03-15
        server.dispatch("POST", "/loans", {"book_id": self.book2["id"],
                                           "member_id": self.member["id"],
                                           "on": "2026-02-01"})  # due 2026-02-15
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [self.book2["id"], self.book["id"]])
        self.assertEqual(late[0]["due"], "2026-02-15")
        self.assertEqual(late[0]["days_late"], 33)
        self.assertEqual(late[1]["days_late"], 5)
        self.assertEqual(late[1]["member_id"], self.member["id"])

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-15")
        self.assertEqual(late, [])
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-16")
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0]["days_late"], 1)

    def test_renewed_loans_use_the_new_due_day(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})  # due 2026-03-29
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(late, [])

    def test_on_defaults_to_today(self):
        self.lend(self.book, on="2000-01-01")
        _, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(len(late), 1)
        self.assertGreater(late[0]["days_late"], 0)

    def test_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-13-01")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommandLine(LoanSetUp):
    def test_overdue_prints_each_loan(self):
        self.lend(self.book, on="2026-03-01")  # due 2026-03-15
        code, lines = run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertIn(
            "book %d  member %d  due 2026-03-15  5 days late" % (self.book["id"], self.member["id"]),
            lines,
        )

    def test_overdue_says_when_nothing_is_late(self):
        code, lines = run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_refuses_a_bad_date(self):
        code, lines = run_cli("overdue", "2026-02-30")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        self.lend(self.book, on="2026-03-01")
        code, lines = run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-03-29"])

    def test_renew_refuses_a_book_not_out(self):
        code, lines = run_cli("renew", str(self.book2["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_refuses_when_no_renewals_are_left(self):
        self.lend(self.book, on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.book["id"]))
        code, lines = run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_new_commands_are_in_the_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("overdue", text)
        self.assertIn("renew", text)


class TestRoutes(unittest.TestCase):
    def test_the_new_routes_are_registered(self):
        routes = {(method, path) for method, path, _ in server.routes.ROUTES}
        self.assertIn(("POST", "/loans/renew"), routes)
        self.assertIn(("GET", "/loans/overdue"), routes)


if __name__ == "__main__":
    unittest.main()
