"""Due dates, renewals and overdue loans."""

import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def new_loan(on=None):
    """Add a book and a member, lend the book, and return (book_id, member_id, loan_json)."""
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    body = {"book_id": book["id"], "member_id": member["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"], member["id"], loan


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_settings_are_in_config(self):
        self.assertEqual(config.LOAN_DAYS, 14)
        self.assertEqual(config.MAX_RENEWALS, 2)

    def test_a_loan_without_on_is_lent_today(self):
        _, _, loan = new_loan()
        self.assertEqual(loan["lent"], date.today().isoformat())
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_with_on_is_due_loan_days_later(self):
        _, _, loan = new_loan(on="2026-12-01")
        self.assertEqual(loan["lent"], "2026-12-01")
        self.assertEqual(loan["due"], "2026-12-15")
        self.assertEqual(loan["renewals"], 0)

    def test_the_loan_days_setting_is_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, _, loan = new_loan(on="2026-12-01")
        self.assertEqual(loan["due"], "2026-12-08")

    def test_every_loan_object_has_the_dates(self):
        book_id, member_id, _ = new_loan(on="2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        _, returned = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(returned["due"], "2026-12-15")
        self.assertEqual(returned["lent"], "2026-12-01")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        for bad in ["2026-13-01", "2026-02-30", "26-12-01", "2026/12/01", "", "tomorrow", 20261201]:
            status, data = server.dispatch(
                "POST", "/loans",
                {"book_id": book["id"], "member_id": member["id"], "on": bad})
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(models.LOANS, [])


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-12-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-12-01")

    def test_renew_twice_then_no_renewals_left(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual((status, loan["due"], loan["renewals"]), (200, "2027-01-12", 2))
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual((status, data), (409, {"error": "no renewals left"}))
        self.assertEqual(models.LOANS[0].due, date(2027, 1, 12))

    def test_renew_a_book_not_out_is_404(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": book["id"]})
        self.assertEqual((status, data), (404, {"error": "the book is not out"}))

    def test_renew_without_book_id_is_400(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_max_renewals_setting_is_read_when_used(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        with mock.patch.object(config, "MAX_RENEWALS", 0):
            status, data = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual((status, data), (409, {"error": "no renewals left"}))


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_lists_late_loans_earliest_due_first(self):
        late_book, late_member, _ = new_loan(on="2026-11-01")  # due 2026-11-15
        new_loan(on="2026-12-20")                              # due 2027-01-03, not late
        _, _, earlier = new_loan(on="2026-10-20")              # due 2026-11-03
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-12-29")
        self.assertEqual(status, 200)
        self.assertEqual([d["due"] for d in data], ["2026-11-03", "2026-11-15"])
        self.assertEqual(data[0]["book_id"], earlier["book_id"])
        self.assertEqual(data[1]["book_id"], late_book)
        self.assertEqual(data[1]["member_id"], late_member)
        self.assertEqual([d["days_late"] for d in data], [56, 44])

    def test_days_late_counts_from_the_on_date(self):
        new_loan(on="2026-12-01")  # due 2026-12-15
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-12-20")
        self.assertEqual(status, 200)
        self.assertEqual(data[0]["days_late"], 5)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        new_loan(on="2026-12-01")  # due 2026-12-15
        status, data = server.dispatch("GET", "/loans/overdue?on=2026-12-15")
        self.assertEqual((status, data), (200, []))

    def test_on_query_must_be_a_date(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=yesterday")
        self.assertEqual((status, data), (400, {"error": "on must be a date, YYYY-MM-DD"}))

    def test_renewed_loan_is_not_overdue_until_its_new_due_day(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        server.dispatch("POST", "/loans/renew", {"book_id": book_id})  # due 2026-12-29
        _, data = server.dispatch("GET", "/loans/overdue?on=2026-12-29")
        self.assertEqual(data, [])
        _, data = server.dispatch("GET", "/loans/overdue?on=2026-12-30")
        self.assertEqual(data[0]["days_late"], 1)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        book_id, member_id, _ = new_loan(on="2026-12-01")
        code, lines = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d  member %d  due 2026-12-15  5 days late"
                                 % (book_id, member_id)])

    def test_overdue_with_nothing_late(self):
        new_loan(on="2026-12-01")
        code, lines = run_cli("overdue", "2026-12-01")
        self.assertEqual((code, lines), (0, ["nothing is overdue"]))

    def test_overdue_defaults_to_today(self):
        new_loan(on="2000-01-01")
        code, lines = run_cli("overdue")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].endswith("days late"))

    def test_overdue_with_a_bad_date(self):
        code, lines = run_cli("overdue", "2026-02-30")
        self.assertEqual((code, lines), (1, ["on must be a date, YYYY-MM-DD"]))

    def test_renew_prints_the_new_due_day(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual((code, lines), (0, ["due 2026-12-29"]))

    def test_renew_a_book_not_out(self):
        code, lines = run_cli("renew", "99")
        self.assertEqual((code, lines), (1, ["the book is not out"]))

    def test_renew_with_no_renewals_left(self):
        book_id, _, _ = new_loan(on="2026-12-01")
        run_cli("renew", str(book_id))
        run_cli("renew", str(book_id))
        code, lines = run_cli("renew", str(book_id))
        self.assertEqual((code, lines), (1, ["no renewals left"]))

    def test_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))


if __name__ == "__main__":
    unittest.main()
