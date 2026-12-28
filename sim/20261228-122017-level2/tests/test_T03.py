import datetime
import io
import unittest

from shelf import cli, config, models, server


def add_book_and_member():
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    return book["id"], member["id"]


def lend_on(book_id, member_id, day):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": day})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()

    def test_a_loan_without_on_is_lent_today(self):
        status, loan = server.dispatch(
            "POST", "/loans", {"book_id": self.book_id, "member_id": self.member_id})
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], models.today())
        lent = datetime.date.fromisoformat(loan["lent"])
        self.assertEqual(loan["due"], (lent + datetime.timedelta(days=14)).isoformat())
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_on_a_day_is_due_loan_days_later(self):
        status, loan = lend_on(self.book_id, self.member_id, "2026-12-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["book_id"], self.book_id)
        self.assertEqual(loan["lent"], "2026-12-01")
        self.assertEqual(loan["due"], "2026-12-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_loan_list_has_the_dates(self):
        lend_on(self.book_id, self.member_id, "2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2026-12-01")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_a_bad_on_is_refused_and_changes_nothing(self):
        for bad in ["2026-02-30", "2026-1-5", "tomorrow", "", 20261201, "2026/12/01"]:
            status, data = lend_on(self.book_id, self.member_id, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])

    def test_loan_days_are_read_when_used(self):
        old = config.LOAN_DAYS
        config.LOAN_DAYS = 7
        try:
            _, loan = lend_on(self.book_id, self.member_id, "2026-12-01")
        finally:
            config.LOAN_DAYS = old
        self.assertEqual(loan["due"], "2026-12-08")


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()
        lend_on(self.book_id, self.member_id, "2026-12-01")

    def test_a_renewal_moves_the_due_day_and_counts(self):
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-12-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-12-01")

    def test_renewals_stop_at_max_renewals(self):
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        self.assertEqual(models.LOANS[0].renewals, config.MAX_RENEWALS)

    def test_a_book_that_is_not_out_cannot_be_renewed(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book_id + 50})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, book = server.dispatch("POST", "/books", {"title": "A", "author": "x"})
        _, other = server.dispatch("POST", "/books", {"title": "B", "author": "y"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.late_book, self.early_book, self.member_id = book["id"], other["id"], member["id"]
        lend_on(self.late_book, self.member_id, "2026-12-05")   # due 2026-12-19
        lend_on(self.early_book, self.member_id, "2026-12-01")  # due 2026-12-15

    def test_overdue_lists_the_late_loans_earliest_due_first(self):
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-12-20")
        self.assertEqual(status, 200)
        self.assertEqual([item["book_id"] for item in late], [self.early_book, self.late_book])
        self.assertEqual(late[0]["days_late"], 5)
        self.assertEqual(late[1]["days_late"], 1)
        self.assertEqual(late[0]["due"], "2026-12-15")
        self.assertEqual(late[0]["member_id"], self.member_id)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-12-19")
        self.assertEqual([item["book_id"] for item in late], [self.early_book])

    def test_overdue_defaults_to_today(self):
        today = datetime.date.today()
        status, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        expected = [item for item in server.dispatch("GET", "/loans/overdue?on=%s" % today.isoformat())[1]]
        self.assertEqual(late, expected)
        for item in late:
            self.assertEqual(item["days_late"], (today - datetime.date.fromisoformat(item["due"])).days)

    def test_a_bad_on_in_overdue_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=nope")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id, self.member_id = add_book_and_member()
        lend_on(self.book_id, self.member_id, "2026-12-01")

    def test_overdue_prints_each_late_loan(self):
        code, lines = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertIn("book %d  member %d  due 2026-12-15  5 days late" % (self.book_id, self.member_id), lines)

    def test_overdue_says_when_nothing_is_late(self):
        code, lines = run_cli("overdue", "2026-12-01")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_refuses_a_bad_date(self):
        code, lines = run_cli("overdue", "2026-13-01")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        code, lines = run_cli("renew", str(self.book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-12-29"])

    def test_renew_says_when_the_book_is_not_out(self):
        code, lines = run_cli("renew", str(self.book_id + 50))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_says_when_no_renewals_are_left(self):
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.book_id))
        code, lines = run_cli("renew", str(self.book_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.startswith("  overdue:") for line in lines))
        self.assertTrue(any(line.startswith("  renew:") for line in lines))


if __name__ == "__main__":
    unittest.main()
