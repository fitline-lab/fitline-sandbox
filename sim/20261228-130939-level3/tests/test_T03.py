import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def lend_on(book_title, member_name, on=None):
    """Add a book and a member, lend the book, and return the book's id."""
    _, book = server.dispatch("POST", "/books", {"title": book_title, "author": "A"})
    _, member = server.dispatch("POST", "/members", {"name": member_name})
    body = {"book_id": book["id"], "member_id": member["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestDates(unittest.TestCase):
    def test_parse_date_accepts_yyyy_mm_dd(self):
        self.assertEqual(models.parse_date("2026-03-04"), date(2026, 3, 4))

    def test_parse_date_rejects_other_text(self):
        for text in ["2026-3-4", "04-03-2026", "2026-02-30", "tomorrow", "", None, 5]:
            with self.assertRaises(ValueError) as ctx:
                models.parse_date(text)
            self.assertEqual(str(ctx.exception), "on must be a date, YYYY-MM-DD")


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_loan_is_lent_today_and_due_in_loan_days(self):
        book_id = lend_on("Dune", "Ada")
        loan = server.dispatch("GET", "/loans")[1][0]
        today = date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + timedelta(days=config.LOAN_DAYS)).isoformat())
        self.assertEqual(loan["renewals"], 0)
        self.assertEqual(loan["book_id"], book_id)

    def test_post_loans_takes_on_as_the_lent_day(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "H"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, loan = server.dispatch(
            "POST", "/loans",
            {"book_id": book["id"], "member_id": member["id"], "on": "2026-01-10"})
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-01-10")
        self.assertEqual(loan["due"], "2026-01-24")
        self.assertEqual(loan["renewals"], 0)

    def test_the_loan_length_is_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            lend_on("Dune", "Ada", on="2026-01-10")
        loan = server.dispatch("GET", "/loans")[1][0]
        self.assertEqual(loan["due"], "2026-01-17")

    def test_a_bad_on_is_400_and_lends_nothing(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "H"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        for bad in ["2026-02-30", "26-01-01", "soon", 20260101]:
            status, data = server.dispatch(
                "POST", "/loans",
                {"book_id": book["id"], "member_id": member["id"], "on": bad})
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])


class TestRenewal(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id = lend_on("Dune", "Ada", on="2026-01-10")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-02-07")  # 2026-01-24 plus LOAN_DAYS
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-01-10")

    def test_renew_a_book_that_is_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_after_max_renewals_is_409(self):
        book_id = lend_on("Dune", "Ada", on="2026-01-10")
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_lists_late_loans_earliest_due_first(self):
        lend_on("Late", "Ada", on="2026-01-10")   # due 2026-01-24
        lend_on("Later", "Bob", on="2026-01-05")  # due 2026-01-19
        lend_on("Fine", "Cy", on="2026-02-01")    # due 2026-02-15
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-02-01")
        self.assertEqual(status, 200)
        self.assertEqual([item["due"] for item in data], ["2026-01-19", "2026-01-24"])
        self.assertEqual([item["days_late"] for item in data], [13, 8])
        self.assertEqual(data[0]["member_id"], 2)

    def test_overdue_defaults_to_today(self):
        lend_on("Old", "Ada", on="2020-01-01")
        status, data = server.dispatch("GET", "/loans/overdue", {})
        self.assertEqual(status, 200)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["days_late"],
                         (date.today() - date(2020, 1, 15)).days)

    def test_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=nope")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        lend_on("Late", "Ada", on="2026-01-10")
        code, lines = run_cli("overdue", "2026-02-01")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book 1  member 1  due 2026-01-24  8 days late"])

    def test_overdue_says_when_nothing_is_late(self):
        lend_on("Fine", "Ada", on="2026-02-01")
        code, lines = run_cli("overdue", "2026-02-01")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_with_a_bad_date_returns_1(self):
        code, lines = run_cli("overdue", "1st")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        book_id = lend_on("Dune", "Ada", on="2026-01-10")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2026-02-07"])

    def test_renew_errors_return_1(self):
        code, lines = run_cli("renew", "7")
        self.assertEqual((code, lines), (1, ["the book is not out"]))
        book_id = lend_on("Dune", "Ada", on="2026-01-10")
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual((code, lines), (1, ["no renewals left"]))


if __name__ == "__main__":
    unittest.main()
