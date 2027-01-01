"""Fines for late returns."""

import io
import unittest
from datetime import date

from shelf import cli, config, models, server


def add_book_and_member(name="Ada"):
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": name})
    return book["id"], member["id"]


def lend(book_id, member_id, on="2027-01-01"):
    """Lend the book; it is due 2027-01-15 (LOAN_DAYS is 14)."""
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def pay(member_id, amount):
    return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})


def member_owes(member_id):
    _, members = server.dispatch("GET", "/members")
    return next(m for m in members if m["id"] == member_id)["owes"]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineFor(unittest.TestCase):
    def setUp(self):
        models.reset()

    def loan(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id)
        return models.find_loan(book_id)

    def test_not_late_is_no_fine(self):
        loan = self.loan()
        self.assertEqual(models.fine_for(loan, date(2027, 1, 15)), 0)
        self.assertEqual(models.fine_for(loan, date(2027, 1, 1)), 0)

    def test_each_day_after_the_due_day_costs_fine_per_day(self):
        loan = self.loan()
        self.assertEqual(models.fine_for(loan, date(2027, 1, 16)), config.FINE_PER_DAY)
        self.assertEqual(models.fine_for(loan, date(2027, 1, 18)), 3 * config.FINE_PER_DAY)

    def test_the_fine_is_at_most_max_fine(self):
        loan = self.loan()
        self.assertEqual(models.fine_for(loan, date(2027, 12, 31)), config.MAX_FINE)

    def test_the_fine_uses_the_settings(self):
        loan = self.loan()
        old_day, old_max = config.FINE_PER_DAY, config.MAX_FINE
        config.FINE_PER_DAY, config.MAX_FINE = 10, 30
        try:
            self.assertEqual(models.fine_for(loan, date(2027, 1, 17)), 20)
            self.assertEqual(models.fine_for(loan, date(2027, 1, 30)), 30)
        finally:
            config.FINE_PER_DAY, config.MAX_FINE = old_day, old_max


class TestReturnFine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_late_return_answers_the_fine_and_the_member_owes_it(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id)
        status, answer = give_back(book_id, "2027-01-18")
        self.assertEqual(status, 200)
        self.assertEqual(answer["book_id"], book_id)
        self.assertEqual(answer["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(member_owes(member_id), 3 * config.FINE_PER_DAY)
        self.assertIsNone(models.find_loan(book_id))

    def test_a_return_on_or_before_the_due_day_has_no_fine(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id)
        status, answer = give_back(book_id, "2027-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)
        self.assertEqual(member_owes(member_id), 0)

    def test_a_return_without_on_is_today(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id, on=date.today().isoformat())
        status, answer = give_back(book_id)
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)

    def test_the_fine_adds_up_over_several_loans(self):
        book_1, member_id = add_book_and_member()
        _, book_2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        lend(book_1, member_id)
        lend(book_2["id"], member_id)
        give_back(book_1, "2027-01-16")
        give_back(book_2["id"], "2027-01-17")
        self.assertEqual(member_owes(member_id), 3 * config.FINE_PER_DAY)

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        book_id, member_id = add_book_and_member()
        lend(book_id, member_id)
        for bad in ["yesterday", "2027-1-20", "2027-02-30", 5]:
            status, data = give_back(book_id, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertIsNotNone(models.find_loan(book_id))
        self.assertEqual(member_owes(member_id), 0)

    def test_a_book_not_out_is_still_404(self):
        book_id, _ = add_book_and_member()
        status, data = give_back(book_id, "2027-01-20")
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_0(self):
        _, member_id = add_book_and_member()
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["id"], member_id)
        self.assertEqual(members[0]["owes"], 0)

    def test_a_member_object_has_owes_as_a_number(self):
        _, member = server.dispatch("POST", "/members", {"name": "Bo"})
        self.assertEqual(member["owes"], 0)
        self.assertIsInstance(member["owes"], int)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owing_member(self, fine=100):
        """A member who owes the fine."""
        _, member_id = add_book_and_member()
        models.add_fine(models.find_member(member_id), fine)
        return member_id

    def test_a_payment_takes_the_amount_off_and_answers_the_member(self):
        member_id = self.owing_member(100)
        status, member = pay(member_id, 30)
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], member_id)
        self.assertEqual(member["owes"], 70)
        self.assertEqual(member_owes(member_id), 70)

    def test_paying_all_of_it_leaves_0(self):
        member_id = self.owing_member(100)
        status, member = pay(member_id, 100)
        self.assertEqual(status, 200)
        self.assertEqual(member["owes"], 0)

    def test_no_such_member_is_404(self):
        status, data = pay(999, 10)
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        member_id = self.owing_member(100)
        for bad in [0, -5, 2.5, "25", True, None]:
            status, data = pay(member_id, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(member_owes(member_id), 100)

    def test_more_than_the_member_owes_is_400_and_changes_nothing(self):
        member_id = self.owing_member(100)
        status, data = pay(member_id, 101)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(member_owes(member_id), 100)

    def test_a_member_owing_nothing_cannot_pay(self):
        _, member_id = add_book_and_member()
        status, data = pay(member_id, 1)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        add_book_and_member()
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_the_fines_are_the_owing_members_most_first_equal_ones_by_id(self):
        ids = [server.dispatch("POST", "/members", {"name": name})[1]["id"]
               for name in ["Ada", "Bo", "Cy", "Di"]]
        models.add_fine(models.find_member(ids[0]), 100)
        models.add_fine(models.find_member(ids[1]), 300)
        models.add_fine(models.find_member(ids[2]), 100)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(data, [
            {"member_id": ids[1], "name": "Bo", "owes": 300},
            {"member_id": ids[0], "name": "Ada", "owes": 100},
            {"member_id": ids[2], "name": "Cy", "owes": 100},
        ])

    def test_a_paid_member_is_not_in_the_list(self):
        _, member_id = add_book_and_member()
        models.add_fine(models.find_member(member_id), 50)
        pay(member_id, 50)
        _, data = server.dispatch("GET", "/fines")
        self.assertEqual(data, [])


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_with_no_fines(self):
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_fines_lines_are_id_name_and_owes(self):
        _, member_id = add_book_and_member("Ada")
        models.add_fine(models.find_member(member_id), 100)
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ada  100" % member_id])

    def test_members_line_ends_with_owes_when_the_member_owes(self):
        _, owing = add_book_and_member("Ada")
        _, clear = add_book_and_member("Bo")
        models.add_fine(models.find_member(owing), 100)
        _, lines = run_cli("members")
        self.assertTrue(any(line.startswith("%d  Ada" % owing) and line.endswith(" owes 100")
                            for line in lines), lines)
        bo = next(line for line in lines if line.startswith("%d  Bo" % clear))
        self.assertNotIn(" owes ", bo)

    def test_pay_prints_what_is_left(self):
        _, member_id = add_book_and_member("Ada")
        models.add_fine(models.find_member(member_id), 100)
        code, lines = run_cli("pay", str(member_id), "40")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 60" % member_id])

    def test_pay_too_much_prints_the_message_and_returns_1(self):
        _, member_id = add_book_and_member("Ada")
        models.add_fine(models.find_member(member_id), 100)
        code, lines = run_cli("pay", str(member_id), "101")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        self.assertEqual(member_owes(member_id), 100)

    def test_pay_a_missing_member_prints_the_message_and_returns_1(self):
        code, lines = run_cli("pay", "999", "10")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_pay_a_bad_amount_prints_the_message_and_returns_1(self):
        _, member_id = add_book_and_member("Ada")
        models.add_fine(models.find_member(member_id), 100)
        code, lines = run_cli("pay", str(member_id), "ten")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_fines_and_pay_have_help_text(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("  fines: ", text)
        self.assertIn("  pay: ", text)


if __name__ == "__main__":
    unittest.main()
