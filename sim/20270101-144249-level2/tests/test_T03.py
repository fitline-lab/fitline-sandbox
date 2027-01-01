import io
import unittest
from datetime import date, timedelta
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


def days_from(text, days):
    return (date.fromisoformat(text) + timedelta(days=days)).isoformat()


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestDueDates(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book, self.member = add_book_and_member()

    def test_a_new_loan_is_lent_today_and_due_in_loan_days(self):
        status, loan = lend(self.book, self.member)
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], date.today().isoformat())
        self.assertEqual(loan["due"], days_from(loan["lent"], config.LOAN_DAYS))
        self.assertEqual(loan["renewals"], 0)

    def test_lent_on_a_given_day(self):
        status, loan = lend(self.book, self.member, on="2027-03-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2027-03-01")
        self.assertEqual(loan["due"], "2027-03-15")

    def test_a_bad_on_is_400_and_changes_nothing(self):
        for bad in ["2027-3-1", "01/03/2027", "2027-02-30", "tomorrow", 20270301]:
            status, data = lend(self.book, self.member, on=bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(server.dispatch("GET", "/loans")[1], [])

    def test_the_loan_list_and_return_have_the_dates(self):
        lend(self.book, self.member, on="2027-03-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2027-03-01")
        self.assertEqual(loans[0]["due"], "2027-03-15")
        status, loan = server.dispatch("POST", "/returns", {"book_id": self.book})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2027-03-15")

    def test_settings_are_read_when_used(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, loan = lend(self.book, self.member, on="2027-03-01")
        self.assertEqual(loan["due"], "2027-03-08")


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book, self.member = add_book_and_member()
        lend(self.book, self.member, on="2027-03-01")

    def test_renew_moves_the_due_day_and_counts(self):
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2027-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2027-03-01")

    def test_renewals_stop_at_max_renewals(self):
        for _ in range(config.MAX_RENEWALS):
            self.assertEqual(server.dispatch("POST", "/loans/renew", {"book_id": self.book})[0], 200)
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.book})
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["renewals"], config.MAX_RENEWALS)

    def test_renewing_a_book_that_is_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book1, self.ada = add_book_and_member()
        self.bob = server.dispatch("POST", "/members", {"name": "Bob"})[1]["id"]
        self.book2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]["id"]
        self.book3 = server.dispatch("POST", "/books", {"title": "Ubik", "author": "Dick"})[1]["id"]
        lend(self.book1, self.ada, on="2027-03-01")    # due 2027-03-15
        lend(self.book2, self.bob, on="2027-02-01")    # due 2027-02-15
        lend(self.book3, self.ada, on="2027-03-10")    # due 2027-03-24

    def test_overdue_lists_the_late_loans_earliest_due_first(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=2027-03-20")
        self.assertEqual(status, 200)
        self.assertEqual([(l["book_id"], l["days_late"]) for l in data],
                         [(self.book2, 33), (self.book1, 5)])
        self.assertEqual(data[1]["due"], "2027-03-15")
        self.assertEqual(data[1]["member_id"], self.ada)

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        _, data = server.dispatch("GET", "/loans/overdue?on=2027-03-15")
        self.assertEqual([l["book_id"] for l in data], [self.book2])

    def test_overdue_defaults_to_today(self):
        book4 = server.dispatch("POST", "/books", {"title": "Hyperion", "author": "Simmons"})[1]["id"]
        lend(book4, self.bob, on="2000-01-01")         # due 2000-01-15, long past
        _, data = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(data[0]["book_id"], book4)
        expected = (date.today() - date(2000, 1, 15)).days
        self.assertEqual(data[0]["days_late"], expected)

    def test_a_bad_on_in_overdue_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book, self.member = add_book_and_member()
        lend(self.book, self.member, on="2027-03-01")

    def test_overdue_prints_the_late_loans(self):
        code, lines = run_cli("overdue", "2027-03-20")
        self.assertEqual(code, 0)
        self.assertIn("book %d  member %d  due 2027-03-15  5 days late" % (self.book, self.member), lines)

    def test_overdue_with_nothing_late(self):
        code, lines = run_cli("overdue", "2027-03-01")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["nothing is overdue"])

    def test_overdue_with_a_bad_date(self):
        code, lines = run_cli("overdue", "March")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["on must be a date, YYYY-MM-DD"])

    def test_renew_prints_the_new_due_day(self):
        code, lines = run_cli("renew", str(self.book))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due 2027-03-29"])

    def test_renew_fails_when_the_book_is_not_out(self):
        code, lines = run_cli("renew", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is not out"])

    def test_renew_fails_with_no_renewals_left(self):
        for _ in range(config.MAX_RENEWALS):
            run_cli("renew", str(self.book))
        code, lines = run_cli("renew", str(self.book))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no renewals left"])

    def test_the_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertIn("  overdue: list the overdue loans: overdue [DATE]", lines)
        self.assertTrue(any(l.startswith("  renew: ") for l in lines))


if __name__ == "__main__":
    unittest.main()
