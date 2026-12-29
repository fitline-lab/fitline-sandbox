"""Fines for late returns, and payments."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend_book(member_id, on="2026-03-01", title="Dune"):
    """Add a book and lend it to the member on the day on; return the book id."""
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    status, loan = server.dispatch(
        "POST", "/loans", {"book_id": book["id"], "member_id": member_id, "on": on}
    )
    assert status == 201, loan
    return book["id"]


def member_by_id(member_id):
    _, members = server.dispatch("GET", "/members")
    return next(m for m in members if m["id"] == member_id)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineForLateReturns(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fine_on_or_before_the_due_day(self):
        member = add_member()
        book = lend_book(member, on="2026-03-01")  # due 2026-03-15
        status, answer = server.dispatch(
            "POST", "/returns", {"book_id": book, "on": "2026-03-15"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)
        self.assertEqual(member_by_id(member)["owes"], 0)

    def test_fine_is_per_day_after_the_due_day(self):
        member = add_member()
        book = lend_book(member, on="2026-03-01")  # due 2026-03-15
        status, answer = server.dispatch(
            "POST", "/returns", {"book_id": book, "on": "2026-03-20"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(answer["book_id"], book)
        self.assertEqual(member_by_id(member)["owes"], 5 * config.FINE_PER_DAY)

    def test_fine_is_capped_at_max_fine(self):
        member = add_member()
        book = lend_book(member, on="2026-03-01")
        status, answer = server.dispatch(
            "POST", "/returns", {"book_id": book, "on": "2027-01-01"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], config.MAX_FINE)
        self.assertEqual(member_by_id(member)["owes"], config.MAX_FINE)

    def test_fine_settings_are_read_when_used(self):
        member = add_member()
        book = lend_book(member, on="2026-03-01")
        with mock.patch.object(config, "FINE_PER_DAY", 100), \
                mock.patch.object(config, "MAX_FINE", 300):
            _, answer = server.dispatch(
                "POST", "/returns", {"book_id": book, "on": "2026-03-17"}
            )
        self.assertEqual(answer["fine"], 200)

    def test_return_without_on_is_today(self):
        member = add_member()
        book = lend_book(member, on="2020-01-01")  # long overdue
        _, answer = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertGreater(answer["fine"], 0)
        self.assertEqual(member_by_id(member)["owes"], answer["fine"])

    def test_bad_on_is_refused_and_the_book_stays_lent(self):
        member = add_member()
        book = lend_book(member)
        for bad in ("2026-13-01", "tomorrow", 20260320, ""):
            status, data = server.dispatch(
                "POST", "/returns", {"book_id": book, "on": bad}
            )
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertIsNotNone(models.find_loan(book))
        self.assertEqual(member_by_id(member)["owes"], 0)

    def test_return_of_a_book_not_out_is_still_404(self):
        status, data = server.dispatch("POST", "/returns", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_fine_is_added_to_what_the_member_already_owes(self):
        member = add_member()
        first = lend_book(member, on="2026-03-01", title="A")
        second = lend_book(member, on="2026-03-01", title="B")
        server.dispatch("POST", "/returns", {"book_id": first, "on": "2026-03-16"})
        server.dispatch("POST", "/returns", {"book_id": second, "on": "2026-03-17"})
        self.assertEqual(member_by_id(member)["owes"], 25 + 50)


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_nothing(self):
        member = add_member()
        self.assertEqual(member_by_id(member)["owes"], 0)

    def test_create_member_answers_owes(self):
        status, data = server.dispatch("POST", "/members", {"name": "Bo"})
        self.assertEqual(status, 201)
        self.assertEqual(data["owes"], 0)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owing_member(self, cents=100):
        member = add_member()
        models.find_member(member).owes = cents
        return member

    def test_a_payment_takes_money_off_the_debt(self):
        member = self.owing_member(100)
        status, data = server.dispatch("POST", "/payments", {"member_id": member, "amount": 40})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member)
        self.assertEqual(data["owes"], 60)
        self.assertEqual(member_by_id(member)["owes"], 60)

    def test_paying_the_whole_debt_is_allowed(self):
        member = self.owing_member(100)
        status, data = server.dispatch("POST", "/payments", {"member_id": member, "amount": 100})
        self.assertEqual(status, 200)
        self.assertEqual(data["owes"], 0)

    def test_no_such_member(self):
        status, data = server.dispatch("POST", "/payments", {"member_id": 99, "amount": 5})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_amount_must_be_a_whole_number_above_zero(self):
        member = self.owing_member(100)
        for bad in (0, -5, 1.5, "5", True, None):
            status, data = server.dispatch(
                "POST", "/payments", {"member_id": member, "amount": bad}
            )
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(member_by_id(member)["owes"], 100)

    def test_more_than_the_member_owes_is_refused(self):
        member = self.owing_member(100)
        status, data = server.dispatch("POST", "/payments", {"member_id": member, "amount": 101})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(member_by_id(member)["owes"], 100)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        add_member("Ada")
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_members_who_owe_most_first_equal_ones_by_id(self):
        low = add_member("Low")
        tie_a = add_member("Tie A")
        tie_b = add_member("Tie B")
        high = add_member("High")
        add_member("Clear")
        models.find_member(low).owes = 25
        models.find_member(tie_a).owes = 50
        models.find_member(tie_b).owes = 50
        models.find_member(high).owes = 75
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        ids = [row["member_id"] for row in data]
        self.assertEqual(ids, [high, tie_a, tie_b, low])
        self.assertEqual(data[0]["name"], "High")
        self.assertEqual(data[0]["owes"], 75)


class TestFineCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_command_says_no_fines(self):
        add_member()
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_fines_command_lists_members_who_owe(self):
        ada = add_member("Ada")
        bo = add_member("Bo")
        models.find_member(ada).owes = 100
        models.find_member(bo).owes = 300
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Bo  300" % bo, "%d  Ada  100" % ada])

    def test_members_command_ends_an_owing_line_with_owes(self):
        ada = add_member("Ada")
        bo = add_member("Bo")
        models.find_member(ada).owes = 100
        _, lines = run_cli("members")
        self.assertIn("%d  Ada owes 100" % ada, lines)
        bo_line = next(line for line in lines if line.startswith("%d  Bo" % bo))
        self.assertNotIn("owes", bo_line)

    def test_pay_command_prints_what_is_left(self):
        ada = add_member("Ada")
        models.find_member(ada).owes = 100
        code, lines = run_cli("pay", str(ada), "30")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 70" % ada])

    def test_pay_command_prints_the_refusal_and_returns_1(self):
        ada = add_member("Ada")
        models.find_member(ada).owes = 100
        code, lines = run_cli("pay", str(ada), "500")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        self.assertEqual(models.find_member(ada).owes, 100)

    def test_pay_command_with_no_such_member(self):
        code, lines = run_cli("pay", "99", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_pay_command_with_a_bad_amount(self):
        ada = add_member("Ada")
        models.find_member(ada).owes = 100
        code, lines = run_cli("pay", str(ada), "lots")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])


if __name__ == "__main__":
    unittest.main()
