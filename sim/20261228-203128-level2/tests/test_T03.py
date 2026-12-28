import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def make_loan(on=None, title="Dune"):
    """Add a book and a member, lend the book (on day on, if given), return the book id."""
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "A"})
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    body = {"book_id": book["id"], "member_id": member["id"]}
    if on is not None:
        body["on"] = on
    status, loan = server.dispatch("POST", "/loans", body)
    assert status == 201, loan
    return book["id"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_loan_without_on_is_lent_today(self):
        book_id = make_loan()
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], date.today().isoformat())
        self.assertEqual(loans[0]["book_id"], book_id)
        self.assertEqual(loans[0]["renewals"], 0)

    def test_a_loan_on_a_day_is_due_loan_days_later(self):
        make_loan(on="2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2026-12-01")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_due_follows_the_setting_when_it_changes(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            make_loan(on="2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["due"], "2026-12-08")

    def test_a_bad_on_is_400_and_nothing_is_lent(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "A"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        body = {"book_id": book["id"], "member_id": member["id"]}
        for bad in ["2026-1-5", "2026-02-30", "yesterday", "20261201", 5, ""]:
            status, data = server.dispatch("POST", "/loans", dict(body, on=bad))
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])

    def test_the_loan_answer_has_the_dates(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "A"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, loan = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": "2026-12-01"})
        self.assertEqual(status, 201)
        self.assertEqual((loan["lent"], loan["due"], loan["renewals"]), ("2026-12-01", "2026-12-15", 0))


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_renew_moves_the_due_day_and_counts(self):
        book_id = make_loan(on="2026-12-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual((loan["due"], loan["renewals"]), ("2026-12-29", 1))
        self.assertEqual(loan["lent"], "2026-12-01")

    def test_renew_twice_then_no_renewals_left(self):
        book_id = make_loan(on="2026-12-01")
        server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual((status, loan["renewals"], loan["due"]), (200, 2, "2027-01-12"))
        self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id}),
                         (409, {"error": "no renewals left"}))

    def test_renew_a_book_that_is_not_out(self):
        self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": 9}),
                         (404, {"error": "the book is not out"}))

    def test_renew_needs_a_book_id(self):
        status, data = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_max_renewals_follows_the_setting(self):
        book_id = make_loan(on="2026-12-01")
        with mock.patch.object(config, "MAX_RENEWALS", 0):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": book_id})[0], 409)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_lists_late_loans_earliest_due_first(self):
        make_loan(on="2026-12-01", title="B1")   # due 2026-12-15
        make_loan(on="2026-11-01", title="B2")   # due 2026-11-15
        make_loan(on="2026-12-10", title="B3")   # due 2026-12-24, not late
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-12-20")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [2, 1])
        self.assertEqual([l["due"] for l in late], ["2026-11-15", "2026-12-15"])
        self.assertEqual([l["days_late"] for l in late], [35, 5])
        self.assertEqual(late[0]["lent"], "2026-11-01")
        self.assertEqual(late[0]["renewals"], 0)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        make_loan(on="2026-12-01")  # due 2026-12-15
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-12-15")[1], [])
        self.assertEqual(len(server.dispatch("GET", "/loans/overdue?on=2026-12-16")[1]), 1)

    def test_overdue_on_is_today_by_default(self):
        make_loan(on="2000-01-01")
        status, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        self.assertEqual(len(late), 1)
        self.assertGreater(late[0]["days_late"], 0)

    def test_overdue_bad_on_is_400(self):
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=soon"),
                         (400, {"error": "on must be a date, YYYY-MM-DD"}))

    def test_renewed_loan_is_not_overdue_until_its_new_due_day(self):
        book_id = make_loan(on="2026-12-01")
        server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(server.dispatch("GET", "/loans/overdue?on=2026-12-20")[1], [])


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_overdue_prints_each_late_loan(self):
        make_loan(on="2026-12-01", title="B1")
        make_loan(on="2026-11-01", title="B2")
        code, text = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        lines = text.splitlines()
        self.assertEqual(len(lines), 2)
        # Each make_loan adds its own member, so book 2 is out to member 2.
        self.assertEqual(lines[0], "book 2  member 2  due 2026-11-15  35 days late")
        self.assertEqual(lines[1], "book 1  member 1  due 2026-12-15  5 days late")

    def test_overdue_with_nothing_late(self):
        code, text = run_cli("overdue", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertIn("nothing is overdue", text)

    def test_overdue_bad_date(self):
        code, text = run_cli("overdue", "2026-13-01")
        self.assertEqual(code, 1)
        self.assertIn("on must be a date, YYYY-MM-DD", text)

    def test_renew_prints_the_new_due_day(self):
        make_loan(on="2026-12-01")
        code, text = run_cli("renew", "1")
        self.assertEqual(code, 0)
        self.assertIn("due 2026-12-29", text)

    def test_renew_errors(self):
        code, text = run_cli("renew", "1")
        self.assertEqual(code, 1)
        self.assertIn("the book is not out", text)
        make_loan(on="2026-12-01")
        run_cli("renew", "1")
        run_cli("renew", "1")
        code, text = run_cli("renew", "1")
        self.assertEqual(code, 1)
        self.assertIn("no renewals left", text)

    def test_new_commands_have_help(self):
        text = run_cli()[1]
        self.assertIn("overdue", text)
        self.assertIn("renew", text)


if __name__ == "__main__":
    unittest.main()
