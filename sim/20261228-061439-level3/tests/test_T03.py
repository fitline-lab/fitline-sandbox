import io
import unittest
from datetime import date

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


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_has_lent_due_and_renewals(self):
        book_id, member_id = book_and_member()
        status, loan = lend(book_id, member_id, on="2026-01-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["lent"], "2026-01-01")
        self.assertEqual(loan["due"], "2026-01-15")
        self.assertEqual(loan["renewals"], 0)

    def test_lent_is_today_by_default(self):
        book_id, member_id = book_and_member()
        _, loan = lend(book_id, member_id)
        self.assertEqual(loan["lent"], date.today().isoformat())
        self.assertEqual(
            loan["due"], (date.today() + models.timedelta(days=config.LOAN_DAYS)).isoformat()
        )

    def test_the_loan_length_is_read_when_used(self):
        book_id, member_id = book_and_member()
        old = config.LOAN_DAYS
        config.LOAN_DAYS = 7
        try:
            _, loan = lend(book_id, member_id, on="2026-01-01")
        finally:
            config.LOAN_DAYS = old
        self.assertEqual(loan["due"], "2026-01-08")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        book_id, member_id = book_and_member()
        for bad in ["2026-1-01", "01-01-2026", "2026-02-30", "tomorrow", 20260101, ""]:
            status, data = lend(book_id, member_id, on=bad)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])

    def test_list_loans_shows_the_dates(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, on="2026-03-10")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2026-03-10")
        self.assertEqual(loans[0]["due"], "2026-03-24")
        self.assertEqual(loans[0]["renewals"], 0)


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, on="2026-01-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-01-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-01-01")

    def test_renew_stops_after_max_renewals(self):
        book_id, member_id = book_and_member()
        lend(book_id, member_id, on="2026-01-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})

    def test_renew_of_a_book_not_out_is_404(self):
        book_id, _ = book_and_member()
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "book_id is needed"})


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_lists_late_loans_earliest_due_first(self):
        book_a, member = book_and_member()
        _, book_b = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        book_c = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})[1]
        lend(book_a, member, on="2026-01-10")   # due 2026-01-24
        lend(book_b["id"], member, on="2026-01-01")  # due 2026-01-15
        lend(book_c["id"], member, on="2026-02-20")  # due 2026-03-06, not late

        status, late = server.dispatch("GET", "/loans/overdue?on=2026-02-01")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [book_b["id"], book_a])
        self.assertEqual(late[0]["days_late"], 17)
        self.assertEqual(late[1]["days_late"], 8)
        self.assertEqual(late[0]["due"], "2026-01-15")

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        book_id, member = book_and_member()
        lend(book_id, member, on="2026-01-01")  # due 2026-01-15
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-01-15")[1], [])
        self.assertEqual(len(server.dispatch("GET", "/loans/overdue?on=2026-01-16")[1]), 1)

    def test_overdue_on_must_be_a_date(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        book_id, member = book_and_member()
        lend(book_id, member, on="2026-01-01")
        code, lines = run_cli("overdue", "2026-01-20")
        self.assertEqual(code, 0)
        self.assertIn("book %d  member %d  due 2026-01-15  5 days late" % (book_id, member), lines)

    def test_overdue_says_when_nothing_is_late(self):
        code, lines = run_cli("overdue", "2026-01-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_rejects_a_bad_date(self):
        code, lines = run_cli("overdue", "20-1-2026")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        book_id, member = book_and_member()
        lend(book_id, member, on="2026-01-01")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-01-29"])

    def test_renew_reports_a_book_not_out(self):
        book_id, _ = book_and_member()
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_reports_no_renewals_left(self):
        book_id, member = book_and_member()
        lend(book_id, member, on="2026-01-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_new_commands_have_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))


if __name__ == "__main__":
    unittest.main()
