import io
import unittest
from datetime import date
from unittest import mock

from shelf import cli, config, models, server


def lend_to(member_name, book_title, lent_on):
    """Add a member and a book, lend the book on `lent_on`, and return (member_id, book_id)."""
    _, member = server.dispatch("POST", "/members", {"name": member_name})
    _, book = server.dispatch("POST", "/books", {"title": book_title, "author": "A"})
    status, loan = server.dispatch(
        "POST", "/loans",
        {"book_id": book["id"], "member_id": member["id"], "on": lent_on},
    )
    assert status == 201, loan
    return member["id"], book["id"]


def owes_of(member_id):
    _, members = server.dispatch("GET", "/members", None)
    return next(m["owes"] for m in members if m["id"] == member_id)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineFor(unittest.TestCase):
    def setUp(self):
        models.reset()

    def loan_due(self, due):
        return models.Loan(1, 1, date(2026, 1, 1), due)

    def test_not_late_costs_nothing(self):
        loan = self.loan_due(date(2026, 2, 15))
        self.assertEqual(models.fine_for(loan, date(2026, 2, 14)), 0)
        self.assertEqual(models.fine_for(loan, date(2026, 2, 15)), 0)

    def test_each_day_after_the_due_day_costs_fine_per_day(self):
        loan = self.loan_due(date(2026, 2, 15))
        self.assertEqual(models.fine_for(loan, date(2026, 2, 18)), 3 * config.FINE_PER_DAY)

    def test_fine_is_capped_at_max_fine(self):
        loan = self.loan_due(date(2026, 2, 1))
        self.assertEqual(models.fine_for(loan, date(2027, 2, 1)), config.MAX_FINE)

    def test_settings_are_read_when_used(self):
        loan = self.loan_due(date(2026, 2, 1))
        with mock.patch.object(config, "FINE_PER_DAY", 10), \
                mock.patch.object(config, "MAX_FINE", 50):
            self.assertEqual(models.fine_for(loan, date(2026, 2, 3)), 20)
            self.assertEqual(models.fine_for(loan, date(2026, 3, 3)), 50)


class TestReturnFine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_late_return_gives_fine_and_member_owes_it(self):
        member_id, book_id = lend_to("Ada", "Dune", "2026-02-01")  # due 2026-02-15
        status, data = server.dispatch(
            "POST", "/returns", {"book_id": book_id, "on": "2026-02-18"}
        )
        self.assertEqual(status, 200, data)
        self.assertEqual(data["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(owes_of(member_id), 3 * config.FINE_PER_DAY)

    def test_return_on_the_due_day_has_no_fine(self):
        member_id, book_id = lend_to("Ada", "Dune", "2026-02-01")
        status, data = server.dispatch(
            "POST", "/returns", {"book_id": book_id, "on": "2026-02-15"}
        )
        self.assertEqual(status, 200, data)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(owes_of(member_id), 0)

    def test_fine_uses_the_renewed_due_day(self):
        member_id, book_id = lend_to("Ada", "Dune", "2026-02-01")  # due 02-15, renewed to 03-01
        status, _ = server.dispatch("POST", "/loans/renew", {"book_id": book_id})
        self.assertEqual(status, 200)
        status, data = server.dispatch(
            "POST", "/returns", {"book_id": book_id, "on": "2026-03-01"}
        )
        self.assertEqual(data["fine"], 0)

    def test_return_without_on_uses_today(self):
        member_id, book_id = lend_to("Ada", "Dune", "2020-01-01")  # long overdue
        status, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(owes_of(member_id), config.MAX_FINE)

    def test_bad_on_is_refused_and_the_book_stays_lent(self):
        _, book_id = lend_to("Ada", "Dune", "2026-02-01")
        status, data = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "15/02/2026"})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertTrue(models.is_out(book_id))

    def test_new_member_owes_zero(self):
        status, member = server.dispatch("POST", "/members", {"name": "Bo"})
        self.assertEqual(status, 201)
        self.assertEqual(member["owes"], 0)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member_id, self.book_id = lend_to("Ada", "Dune", "2026-02-01")
        server.dispatch("POST", "/returns", {"book_id": self.book_id, "on": "2026-02-18"})  # owes 75

    def pay(self, body):
        return server.dispatch("POST", "/payments", body)

    def test_payment_takes_the_amount_off(self):
        status, data = self.pay({"member_id": self.member_id, "amount": 25})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["id"], self.member_id)
        self.assertEqual(data["owes"], 50)
        self.assertEqual(owes_of(self.member_id), 50)

    def test_paying_all_clears_the_debt(self):
        status, data = self.pay({"member_id": self.member_id, "amount": 75})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["owes"], 0)

    def test_no_such_member(self):
        status, data = self.pay({"member_id": 99, "amount": 5})
        self.assertEqual((status, data), (404, {"error": "no such member"}))

    def test_amount_must_be_a_whole_number_above_zero(self):
        for amount in [0, -5, "5", 2.5, None]:
            status, data = self.pay({"member_id": self.member_id, "amount": amount})
            self.assertEqual(status, 400, amount)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})

    def test_more_than_owed_is_refused(self):
        status, data = self.pay({"member_id": self.member_id, "amount": 76})
        self.assertEqual((status, data), (400, {"error": "that is more than the member owes"}))
        self.assertEqual(owes_of(self.member_id), 75)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/fines", None), (200, []))

    def test_most_owed_first_then_by_id(self):
        cy, _ = lend_to("Cy", "A", "2026-02-01")
        ada, _ = lend_to("Ada", "B", "2026-02-01")
        bo, _ = lend_to("Bo", "C", "2026-02-01")
        models.add_fine(cy, 50)
        models.add_fine(ada, 50)
        models.add_fine(bo, 100)
        status, rows = server.dispatch("GET", "/fines", None)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(r["member_id"], r["name"], r["owes"]) for r in rows],
            [(bo, "Bo", 100), (cy, "Cy", 50), (ada, "Ada", 50)],
        )

    def test_members_who_owe_nothing_are_left_out(self):
        server.dispatch("POST", "/members", {"name": "Dee"})
        _, rows = server.dispatch("GET", "/fines", None)
        self.assertEqual(rows, [])


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_command_lists_debtors(self):
        ada, _ = lend_to("Ada", "Dune", "2026-02-01")
        models.add_fine(ada, 100)
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ada  100" % ada])

    def test_fines_command_says_no_fines(self):
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_members_line_ends_with_owes_for_a_debtor(self):
        ada, _ = lend_to("Ada", "Dune", "2026-02-01")
        models.add_fine(ada, 100)
        _, lines = run_cli("members")
        self.assertTrue(any(line.startswith("%d  Ada" % ada) and line.endswith(" owes 100")
                            for line in lines), lines)

    def test_pay_prints_what_is_left(self):
        ada, _ = lend_to("Ada", "Dune", "2026-02-01")
        models.add_fine(ada, 100)
        code, lines = run_cli("pay", str(ada), "40")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 60" % ada])

    def test_pay_prints_the_error_and_returns_1(self):
        ada, _ = lend_to("Ada", "Dune", "2026-02-01")
        code, lines = run_cli("pay", str(ada), "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])

    def test_pay_unknown_member(self):
        code, lines = run_cli("pay", "42", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])


if __name__ == "__main__":
    unittest.main()
