import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


DAY = datetime.date


def lend_book(book_title="Dune", on=None, member="Ada"):
    """Add a book and a member, lend the book, and return (book_id, member_id)."""
    _, book = server.dispatch("POST", "/books", {"title": book_title, "author": "X"})
    _, person = server.dispatch("POST", "/members", {"name": member})
    body = {"book_id": book["id"], "member_id": person["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"], person["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_has_lent_due_and_renewals(self):
        book_id, member_id = lend_book(on="2026-03-01")
        loan = server.dispatch("GET", "/loans")[1][0]
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["member_id"], member_id)
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_post_answer_carries_the_dates(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "X"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, loan = server.dispatch(
            "POST", "/loans",
            {"book_id": book["id"], "member_id": member["id"], "on": "2026-03-01"},
        )
        self.assertEqual(status, 201)
        self.assertEqual((loan["lent"], loan["due"], loan["renewals"]), ("2026-03-01", "2026-03-15", 0))

    def test_lent_is_today_by_default(self):
        lend_book()
        loan = server.dispatch("GET", "/loans")[1][0]
        today = datetime.date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + datetime.timedelta(days=config.LOAN_DAYS)).isoformat())

    def test_a_bad_on_is_400_and_lends_nothing(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "X"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        for bad in ["2026-13-01", "2026-02-30", "26-03-01", "2026/03/01", "tomorrow", "", 20260301]:
            status, data = server.dispatch(
                "POST", "/loans",
                {"book_id": book["id"], "member_id": member["id"], "on": bad},
            )
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])

    def test_the_loan_period_is_read_from_config(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            lend_book(on="2026-03-01")
        loan = server.dispatch("GET", "/loans")[1][0]
        self.assertEqual(loan["due"], "2026-03-08")


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id, _ = lend_book(on="2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["book_id"], book_id)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(server.dispatch("GET", "/loans")[1][0]["renewals"], 1)

    def test_renew_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 99})
        self.assertEqual((status, data), (404, {"error": "the book is not out"}))

    def test_renewals_stop_at_the_limit(self):
        book_id, _ = lend_book(on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual((status, data), (409, {"error": "no renewals left"}))
        self.assertEqual(server.dispatch("GET", "/loans")[1][0]["renewals"], config.MAX_RENEWALS)

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_lists_late_loans_earliest_due_first(self):
        late_book, late_member = lend_book("Late", on="2026-03-01", member="Ada")   # due 03-15
        early_book, early_member = lend_book("Early", on="2026-02-01", member="Bob")  # due 02-15
        lend_book("Fresh", on="2026-03-10", member="Cy")  # due 03-24, not overdue
        status, rows = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(status, 200)
        self.assertEqual([r["book_id"] for r in rows], [early_book, late_book])
        self.assertEqual(rows[0]["due"], "2026-02-15")
        self.assertEqual(rows[0]["days_late"], (DAY(2026, 3, 20) - DAY(2026, 2, 15)).days)
        self.assertEqual(rows[1]["days_late"], 5)
        self.assertEqual(rows[1]["member_id"], late_member)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        lend_book(on="2026-03-01")  # due 2026-03-15
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-03-15")[1], [])
        self.assertEqual(len(server.dispatch("GET", "/loans/overdue?on=2026-03-16")[1]), 1)

    def test_overdue_uses_the_renewed_due_day(self):
        book_id, _ = lend_book(on="2026-03-01")
        server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-03-20")[1], [])

    def test_overdue_defaults_to_today(self):
        lend_book(on="2000-01-01")
        rows = server.dispatch("GET", "/loans/overdue")[1]
        self.assertEqual(len(rows), 1)
        self.assertGreater(rows[0]["days_late"], 0)

    def test_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-02-30")
        self.assertEqual((status, data), (400, {"error": "on must be a date, YYYY-MM-DD"}))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        book_id, member_id = lend_book("Late", on="2026-03-01")
        code, lines = run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("book %d  member %d  due 2026-03-15  5 days late" % (book_id, member_id), lines[0])

    def test_overdue_nothing_late(self):
        lend_book(on="2026-03-01")
        code, lines = run_cli("overdue", "2026-03-10")
        self.assertEqual((code, lines), (0, ["nothing is overdue"]))

    def test_overdue_bad_date(self):
        code, lines = run_cli("overdue", "2026-02-30")
        self.assertEqual((code, lines), (1, ["on must be a date, YYYY-MM-DD"]))

    def test_overdue_help_is_listed(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))

    def test_renew_prints_the_new_due_day(self):
        book_id, _ = lend_book(on="2026-03-01")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-03-29"])

    def test_renew_a_book_not_out(self):
        code, lines = run_cli("renew", "99")
        self.assertEqual((code, lines), (1, ["the book is not out"]))

    def test_renew_with_no_renewals_left(self):
        book_id, _ = lend_book(on="2026-03-01")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual((code, lines), (1, ["no renewals left"]))


if __name__ == "__main__":
    unittest.main()
