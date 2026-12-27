import contextlib
import datetime
import io
import unittest

from shelf import cli, config, models, server


def book_and_member():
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


class TestDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_gets_lent_due_and_renewals(self):
        book_id, member_id = book_and_member()
        status, loan = lend(book_id, member_id, "2026-12-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-12-01")
        self.assertEqual(loan["due"], "2026-12-15")
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_is_lent_today_by_default(self):
        book_id, member_id = book_and_member()
        _, loan = lend(book_id, member_id)
        today = datetime.date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + datetime.timedelta(days=14)).isoformat())

    def test_loan_days_is_read_when_used(self):
        book_id, member_id = book_and_member()
        old = config.LOAN_DAYS
        config.LOAN_DAYS = 7
        try:
            _, loan = lend(book_id, member_id, "2026-12-01")
        finally:
            config.LOAN_DAYS = old
        self.assertEqual(loan["due"], "2026-12-08")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        book_id, member_id = book_and_member()
        for bad in ["2026-13-01", "2026-12-1", "1 Dec 2026", "20261201", 20261201]:
            self.assertEqual(
                lend(book_id, member_id, bad),
                (400, {"error": "on must be a date, YYYY-MM-DD"}),
            )
        self.assertEqual(models.LOANS, [])

    def test_the_loan_list_has_the_dates(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        self.assertEqual(loans[0]["renewals"], 0)


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renewing_moves_the_due_day_and_counts(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-12-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-12-01")

    def test_a_loan_renews_at_most_max_renewals_times(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        self.assertEqual(
            server.dispatch("POST", "/loans/renew", {"book_id": book_id}),
            (409, {"error": "no renewals left"}),
        )

    def test_a_book_that_is_not_out_cannot_be_renewed(self):
        book_id, _ = book_and_member()
        self.assertEqual(
            server.dispatch("POST", "/loans/renew", {"book_id": book_id}),
            (404, {"error": "the book is not out"}),
        )

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_the_renewal_count_is_read_when_used(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        old = config.MAX_RENEWALS
        config.MAX_RENEWALS = 0
        try:
            self.assertEqual(
                server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 409
            )
        finally:
            config.MAX_RENEWALS = old


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def make_loans(self):
        """Three loans: due 2026-12-15, 2026-12-05 and 2027-01-10."""
        first = book_and_member()
        lend(first[0], first[1], "2026-12-01")
        second = book_and_member()
        lend(second[0], second[1], "2026-11-21")
        third = book_and_member()
        lend(third[0], third[1], "2026-12-27")
        return first, second, third

    def test_overdue_lists_late_loans_earliest_due_first(self):
        first, second, _ = self.make_loans()
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-12-20")
        self.assertEqual(status, 200)
        self.assertEqual([item["book_id"] for item in data], [second[0], first[0]])
        self.assertEqual(data[0]["due"], "2026-12-05")
        self.assertEqual(data[0]["days_late"], 15)
        self.assertEqual(data[1]["days_late"], 5)
        self.assertEqual(data[1]["member_id"], first[1])

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        first, _, _ = self.make_loans()
        _, data = server.dispatch("GET", "/loans/overdue?on=2026-12-15")
        self.assertNotIn(first[0], [item["book_id"] for item in data])

    def test_overdue_on_defaults_to_today(self):
        self.make_loans()
        _, data = server.dispatch("GET", "/loans/overdue")
        today = datetime.date.today()
        for item in data:
            self.assertLess(datetime.date.fromisoformat(item["due"]), today)

    def test_overdue_with_a_bad_on_is_400(self):
        self.make_loans()
        self.assertEqual(
            server.dispatch("GET", "/loans/overdue?on=yesterday"),
            (400, {"error": "on must be a date, YYYY-MM-DD"}),
        )


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        code, lines = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertEqual(
            lines,
            ["book %d  member %d  due 2026-12-15  5 days late" % (book_id, member_id)],
        )

    def test_overdue_says_when_nothing_is_late(self):
        code, lines = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_with_a_bad_date_returns_1(self):
        code, lines = run_cli("overdue", "2026-02-30")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-12-29"])

    def test_renew_of_a_book_not_out_returns_1(self):
        book_id, _ = book_and_member()
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_with_no_renewals_left_returns_1(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, "2026-12-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_help_lists_the_new_commands(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("overdue", text)
        self.assertIn("renew", text)
