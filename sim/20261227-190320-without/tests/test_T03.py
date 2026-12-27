import io
import unittest
from datetime import date, timedelta
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLoanDates(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, **extra):
        body = {"book_id": self.book["id"], "member_id": self.member["id"]}
        body.update(extra)
        return server.dispatch("POST", "/loans", body)

    def test_a_loan_is_lent_today_by_default(self):
        status, loan = self.lend()
        self.assertEqual(status, 201)
        today = date.today()
        self.assertEqual(loan["lent"], today.isoformat())
        self.assertEqual(loan["due"], (today + timedelta(days=config.LOAN_DAYS)).isoformat())
        self.assertEqual(loan["renewals"], 0)

    def test_a_loan_takes_the_day_it_is_lent_on(self):
        status, loan = self.lend(on="2026-12-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["lent"], "2026-12-01")
        self.assertEqual(loan["due"], "2026-12-15")

    def test_the_due_day_follows_the_setting(self):
        with mock.patch.object(config, "LOAN_DAYS", 7):
            _, loan = self.lend(on="2026-12-01")
        self.assertEqual(loan["due"], "2026-12-08")

    def test_a_bad_date_is_refused_and_nothing_changes(self):
        for bad in ["2026-02-30", "27/12/2026", "2026-1-5", "", 20261227]:
            with self.subTest(on=bad):
                self.assertEqual(self.lend(on=bad),
                                 (400, {"error": "on must be a date, YYYY-MM-DD"}))
        self.assertEqual(server.dispatch("GET", "/loans"), (200, []))

    def test_loans_list_their_dates(self):
        self.lend(on="2026-12-01")
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["lent"], "2026-12-01")
        self.assertEqual(loans[0]["due"], "2026-12-15")
        self.assertEqual(loans[0]["renewals"], 0)


class TestRenew(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.book_id = book["id"]
        server.dispatch("POST", "/loans", {"book_id": self.book_id, "member_id": member["id"],
                                           "on": "2026-12-01"})

    def renew(self):
        return server.dispatch("POST", "/loans/renew", {"book_id": self.book_id})

    def test_a_renewal_moves_the_due_day_later(self):
        status, loan = self.renew()
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-12-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-12-01")

    def test_no_renewals_are_left_after_the_maximum(self):
        with mock.patch.object(config, "MAX_RENEWALS", 2):
            self.renew()
            self.renew()
            self.assertEqual(self.renew(), (409, {"error": "no renewals left"}))
        _, loans = server.dispatch("GET", "/loans")
        self.assertEqual(loans[0]["renewals"], 2)
        self.assertEqual(loans[0]["due"], "2027-01-12")

    def test_a_book_that_is_not_out_cannot_be_renewed(self):
        server.dispatch("POST", "/returns", {"book_id": self.book_id})
        self.assertEqual(self.renew(), (404, {"error": "the book is not out"}))

    def test_renew_needs_a_book_id(self):
        self.assertEqual(server.dispatch("POST", "/loans/renew", {}),
                         (400, {"error": "book_id is needed"}))


class TestOverdue(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = models.add_member("Ada")
        for title, day in [("A", "2026-12-10"), ("B", "2026-12-01"), ("C", "2026-12-20")]:
            book = models.add_book(title, "X")
            models.lend(book.id, self.member.id, on=day)
        # Due days: A 12-24, B 12-15, C 01-03.

    def test_overdue_loans_are_listed_earliest_due_first(self):
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-12-27")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [2, 1])
        self.assertEqual(late[0]["due"], "2026-12-15")
        self.assertEqual(late[0]["days_late"], 12)
        self.assertEqual(late[1]["days_late"], 3)
        self.assertEqual(late[0]["lent"], "2026-12-01")

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-12-15")
        self.assertEqual(late, [])

    def test_the_day_defaults_to_today(self):
        status, late = server.dispatch("GET", "/loans/overdue")
        self.assertEqual(status, 200)
        _, on_today = server.dispatch("GET", "/loans/overdue?on=%s" % date.today().isoformat())
        self.assertEqual(late, on_today)

    def test_a_bad_on_is_refused(self):
        for target in ["/loans/overdue?on=2026-13-01", "/loans/overdue?on="]:
            with self.subTest(target=target):
                self.assertEqual(server.dispatch("GET", target),
                                 (400, {"error": "on must be a date, YYYY-MM-DD"}))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = models.add_member("Ada")
        for title, day in [("A", "2026-12-10"), ("B", "2026-12-01")]:
            book = models.add_book(title, "X")
            models.lend(book.id, self.member.id, on=day)

    def test_overdue_prints_each_late_loan(self):
        code, lines = run_cli("overdue", "2026-12-27")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "book 2  member 1  due 2026-12-15  12 days late",
            "book 1  member 1  due 2026-12-24  3 days late",
        ])

    def test_overdue_says_when_nothing_is_late(self):
        code, lines = run_cli("overdue", "2026-12-01")
        self.assertEqual((code, lines), (0, ["nothing is overdue"]))

    def test_overdue_refuses_a_bad_date(self):
        code, lines = run_cli("overdue", "2026-02-30")
        self.assertEqual((code, lines), (1, ["on must be a date, YYYY-MM-DD"]))

    def test_renew_prints_the_new_due_day(self):
        code, lines = run_cli("renew", "2")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["due %s" % (date(2026, 12, 15) + timedelta(days=config.LOAN_DAYS)).isoformat()])

    def test_renew_refuses_a_book_that_is_not_out(self):
        self.assertEqual(run_cli("renew", "99"), (1, ["the book is not out"]))

    def test_renew_stops_at_the_maximum(self):
        with mock.patch.object(config, "MAX_RENEWALS", 1):
            self.assertEqual(run_cli("renew", "2")[0], 0)
            self.assertEqual(run_cli("renew", "2"), (1, ["no renewals left"]))

    def test_the_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("overdue:") for line in lines))
        self.assertTrue(any(line.strip().startswith("renew:") for line in lines))


if __name__ == "__main__":
    unittest.main()
