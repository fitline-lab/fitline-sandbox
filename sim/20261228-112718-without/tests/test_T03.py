"""Due dates, renewals and overdue loans."""

import io
import unittest
from datetime import date
from unittest import mock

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


class TestDueDates(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()

    def test_a_loan_has_lent_due_and_renewals(self):
        status, loan = lend(self.book_id, self.member_id, "2026-03-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_loan_is_lent_today_by_default(self):
        with mock.patch.object(models, "today", return_value=date(2026, 5, 10)):
            _, loan = lend(self.book_id, self.member_id)
        self.assertEqual(loan["lent"], "2026-05-10")
        self.assertEqual(loan["due"], "2026-05-24")

    def test_loan_days_are_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, loan = lend(self.book_id, self.member_id, "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-08")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        for bad in ["2026-02-30", "2026-3-1", "tomorrow", "20260301", 5]:
            status, data = lend(self.book_id, self.member_id, bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])

    def test_the_loan_list_shows_the_dates(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["due"], "2026-03-15")
        self.assertEqual(loans[0]["renewals"], 0)


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()

    def test_renew_moves_the_due_day_and_counts(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-03-01")

    def test_renewals_stop_at_max(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})

    def test_renewing_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, self.bob = server.dispatch("POST", "/members", {"name": "Bob"})
        self.book_a = server.dispatch("POST", "/books", {"title": "A", "author": "X"})[1]["id"]
        self.book_b = server.dispatch("POST", "/books", {"title": "B", "author": "X"})[1]["id"]
        self.book_c = server.dispatch("POST", "/books", {"title": "C", "author": "X"})[1]["id"]

    def test_overdue_lists_loans_due_before_the_day_earliest_first(self):
        lend(self.book_a, self.ada["id"], "2026-03-10")  # due 03-24
        lend(self.book_b, self.bob["id"], "2026-02-01")  # due 02-15
        lend(self.book_c, self.ada["id"], "2026-03-20")  # due 04-03, not overdue
        status, rows = server.dispatch("GET", "/loans/overdue?on=2026-03-25")
        self.assertEqual(status, 200)
        self.assertEqual([r["book_id"] for r in rows], [self.book_b, self.book_a])
        self.assertEqual(rows[0]["days_late"], _days_between("2026-02-15", "2026-03-25"))
        self.assertEqual(rows[1]["days_late"], 1)

    def test_on_sets_the_day_and_days_late_count_from_it(self):
        lend(self.book_a, self.ada["id"], "2026-03-01")  # due 03-15
        status, rows = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["days_late"], 5)
        self.assertEqual(rows[0]["due"], "2026-03-15")
        self.assertEqual(rows[0]["member_id"], self.ada["id"])

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        lend(self.book_a, self.ada["id"], "2026-03-01")
        _, rows = server.dispatch("GET", "/loans/overdue?on=2026-03-15")
        self.assertEqual(rows, [])

    def test_today_is_the_default_day(self):
        lend(self.book_a, self.ada["id"], "2026-03-01")
        with mock.patch.object(models, "today", return_value=date(2026, 4, 1)):
            _, rows = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(rows[0]["days_late"], 17)

    def test_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()

    def test_overdue_prints_each_loan(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        code, lines = run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertIn(
            "book %d  member %d  due 2026-03-15  5 days late" % (self.book_id, self.member_id),
            lines)

    def test_overdue_says_when_nothing_is_late(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        code, lines = run_cli("overdue", "2026-03-01")
        self.assertEqual(code, 0)
        self.assertIn("nothing is overdue", lines)

    def test_overdue_with_a_bad_date_is_1(self):
        code, lines = run_cli("overdue", "2026-13-01")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        lend(self.book_id, self.member_id, "2026-03-01")
        code, lines = run_cli("renew", str(self.book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-03-29"])

    def test_renew_errors_return_1(self):
        code, lines = run_cli("renew", str(self.book_id))
        self.assertEqual((code, lines), (1, ["the book is not out"]))
        lend(self.book_id, self.member_id, "2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.book_id))
        code, lines = run_cli("renew", str(self.book_id))
        self.assertEqual((code, lines), (1, ["no renewals left"]))

    def test_the_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))


def _days_between(start, end):
    from datetime import date as d
    return (d.fromisoformat(end) - d.fromisoformat(start)).days


if __name__ == "__main__":
    unittest.main()
