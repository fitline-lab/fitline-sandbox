"""Due dates, renewals and overdue loans."""

import datetime
import io
import unittest

from shelf import cli, config, models, server

DATE_ERROR = "on must be a date, YYYY-MM-DD"


class Base(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.other = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, on=None, book=None):
        body = {"book_id": (book or self.book)["id"], "member_id": self.member["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/loans", body)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()


class TestLoanDates(Base):
    def test_a_loan_has_lent_due_and_renewals(self):
        status, loan = self.lend(on="2026-03-01")
        self.assertEqual(status, 201)
        self.assertEqual(loan["book_id"], self.book["id"])
        self.assertEqual(loan["lent"], "2026-03-01")
        self.assertEqual(loan["due"], "2026-03-15")
        self.assertEqual(loan["renewals"], 0)

    def test_lent_is_today_by_default(self):
        _, loan = self.lend()
        self.assertEqual(loan["lent"], datetime.date.today().isoformat())
        due = datetime.date.today() + datetime.timedelta(days=config.LOAN_DAYS)
        self.assertEqual(loan["due"], due.isoformat())

    def test_the_loan_list_has_the_dates(self):
        self.lend(on="2026-03-01")
        status, loans = server.dispatch("GET", "/loans")
        self.assertEqual(status, 200)
        self.assertEqual(loans[0]["due"], "2026-03-15")
        self.assertEqual(loans[0]["renewals"], 0)

    def test_a_bad_on_is_400_and_changes_nothing(self):
        for bad in ["2026-02-30", "2026-3-1", "tomorrow", "", 20260301, "2026-03-01x"]:
            status, data = self.lend(on=bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": DATE_ERROR})
        self.assertEqual(models.LOANS, [])


class TestRenew(Base):
    def test_renew_moves_the_due_day_and_counts(self):
        self.lend(on="2026-03-01")
        status, loan = server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(loan["due"], "2026-03-29")
        self.assertEqual(loan["renewals"], 1)
        self.assertEqual(loan["lent"], "2026-03-01")

    def test_renew_twice_then_no_renewals_left(self):
        self.lend(on="2026-03-01")
        body = {"book_id": self.book["id"]}
        self.assertEqual(server.dispatch("POST", "/loans/renew", body)[0], 200)
        status, loan = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual(status, 200)
        self.assertEqual(loan["renewals"], 2)
        self.assertEqual(loan["due"], "2026-04-12")
        status, data = server.dispatch("POST", "/loans/renew", body)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "no renewals left"})

    def test_renew_a_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/loans/renew", {"book_id": self.other["id"]})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_renew_needs_a_book_id(self):
        status, _ = server.dispatch("POST", "/loans/renew", {})
        self.assertEqual(status, 400)

    def test_renew_command(self):
        self.lend(on="2026-03-01")
        self.assertEqual(self.run_cli("renew", str(self.book["id"])), (0, ["due 2026-03-29"]))
        self.run_cli("renew", str(self.book["id"]))
        code, lines = self.run_cli("renew", str(self.book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("no renewals left", lines)

    def test_renew_command_for_a_book_not_out(self):
        code, lines = self.run_cli("renew", str(self.other["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is not out", lines)


class TestOverdue(Base):
    def setUp(self):
        super().setUp()
        _, self.third = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        self.lend(on="2026-03-01")                       # due 2026-03-15
        self.lend(on="2026-02-01", book=self.other)      # due 2026-02-15
        _, member2 = server.dispatch("POST", "/members", {"name": "Bo"})
        server.dispatch("POST", "/loans", {
            "book_id": self.third["id"], "member_id": member2["id"], "on": "2026-03-20"})

    def test_overdue_lists_the_late_loans_earliest_due_first(self):
        status, late = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertEqual(status, 200)
        self.assertEqual([l["book_id"] for l in late], [self.other["id"], self.book["id"]])
        self.assertEqual(late[0]["due"], "2026-02-15")
        self.assertEqual(late[0]["days_late"], 33)
        self.assertEqual(late[1]["days_late"], 5)
        self.assertEqual(late[1]["lent"], "2026-03-01")

    def test_a_loan_due_on_the_day_is_not_overdue(self):
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-15")
        self.assertEqual([l["book_id"] for l in late], [self.other["id"]])

    def test_overdue_on_defaults_to_today(self):
        _, late = server.dispatch("GET", "/loans/overdue")
        today = datetime.date.today()
        late_loans = [l for l in models.LOANS if datetime.date.fromisoformat(l.due) < today]
        expected = [l.book_id for l in sorted(late_loans, key=lambda l: l.due)]
        self.assertEqual([l["book_id"] for l in late], expected)

    def test_overdue_with_a_bad_on_is_400(self):
        status, data = server.dispatch("GET", "/loans/overdue?on=soon")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": DATE_ERROR})

    def test_renewed_loan_is_no_longer_overdue(self):
        server.dispatch("POST", "/loans/renew", {"book_id": self.book["id"]})
        _, late = server.dispatch("GET", "/loans/overdue?on=2026-03-20")
        self.assertNotIn(self.book["id"], [l["book_id"] for l in late])

    def test_overdue_command_lines(self):
        code, lines = self.run_cli("overdue", "2026-03-20")
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "book %d  member %d  due 2026-02-15  33 days late"
                         % (self.other["id"], self.member["id"]))
        self.assertEqual(lines[1], "book %d  member %d  due 2026-03-15  5 days late"
                         % (self.book["id"], self.member["id"]))
        self.assertEqual(len(lines), 2)

    def test_overdue_command_nothing_late(self):
        self.assertEqual(self.run_cli("overdue", "2026-01-01"), (0, ["nothing is overdue"]))

    def test_overdue_command_bad_date(self):
        self.assertEqual(self.run_cli("overdue", "2026-13-01"), (1, [DATE_ERROR]))


class TestHelp(unittest.TestCase):
    def test_new_commands_have_help(self):
        for name in ["overdue", "renew"]:
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
