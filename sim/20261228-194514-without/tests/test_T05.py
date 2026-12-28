import io
import unittest
from datetime import date, timedelta

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def lend(book_id, member_id, on):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def pay(member_id, amount):
    return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})


class TestFines(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]

    def late_return(self, days_late):
        # Lent on 2026-01-01, due 2026-01-15 (LOAN_DAYS 14).
        lend(self.book["id"], self.member["id"], "2026-01-01")
        day = date(2026, 1, 15) + timedelta(days=days_late)
        return give_back(self.book["id"], day.isoformat())

    def owes(self):
        return next(m["owes"] for m in server.dispatch("GET", "/members")[1]
                    if m["id"] == self.member["id"])

    def test_a_new_member_owes_nothing(self):
        self.assertEqual(self.member["owes"], 0)
        self.assertEqual(self.owes(), 0)

    def test_a_return_on_the_due_day_is_not_late(self):
        status, loan = self.late_return(0)
        self.assertEqual(status, 200)
        self.assertEqual(loan["fine"], 0)
        self.assertEqual(self.owes(), 0)

    def test_each_day_after_the_due_day_costs_fine_per_day(self):
        status, loan = self.late_return(3)
        self.assertEqual(status, 200)
        self.assertEqual(loan["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(self.owes(), 3 * config.FINE_PER_DAY)

    def test_the_fine_is_capped_at_max_fine(self):
        status, loan = self.late_return(200)
        self.assertEqual(loan["fine"], config.MAX_FINE)
        self.assertEqual(self.owes(), config.MAX_FINE)

    def test_the_return_is_refused_on_a_bad_day_and_the_book_stays_lent(self):
        lend(self.book["id"], self.member["id"], "2026-01-01")
        status, data = give_back(self.book["id"], "2026-02-30")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(len(server.dispatch("GET", "/loans")[1]), 1)
        self.assertEqual(self.owes(), 0)

    def test_a_return_of_a_book_not_out_is_404(self):
        status, data = give_back(self.book["id"])
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_the_fines_are_added_up_on_the_member(self):
        lend(self.book["id"], self.member["id"], "2026-01-01")
        give_back(self.book["id"], "2026-01-16")
        book2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]
        lend(book2["id"], self.member["id"], "2026-01-01")
        give_back(book2["id"], "2026-01-17")
        self.assertEqual(self.owes(), 25 + 50)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        lend(self.book["id"], self.member["id"], "2026-01-01")
        give_back(self.book["id"], "2026-01-18")  # 3 days late: 75 cents

    def test_a_payment_takes_the_amount_off_the_debt(self):
        status, member = pay(self.member["id"], 25)
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], self.member["id"])
        self.assertEqual(member["owes"], 50)

    def test_a_payment_for_no_member_is_404(self):
        status, data = pay(999, 10)
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        for bad in [0, -5, 2.5, "10", None, True]:
            status, data = pay(self.member["id"], bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(models.find_member(self.member["id"]).owes, 75)

    def test_more_than_the_member_owes_is_400_and_nothing_changes(self):
        status, data = pay(self.member["id"], 76)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(models.find_member(self.member["id"]).owes, 75)

    def test_paying_the_whole_debt_leaves_nothing(self):
        status, member = pay(self.member["id"], 75)
        self.assertEqual(status, 200)
        self.assertEqual(member["owes"], 0)
        status, data = pay(self.member["id"], 1)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def make_debt(self, name, owes):
        member = models.add_member(name)
        member.owes = owes
        return member

    def test_members_who_owe_money_are_listed_most_first_then_by_id(self):
        self.make_debt("Ada", 100)
        self.make_debt("Bob", 0)
        self.make_debt("Cy", 300)
        self.make_debt("Di", 100)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual([(f["member_id"], f["name"], f["owes"]) for f in data],
                         [(3, "Cy", 300), (1, "Ada", 100), (4, "Di", 100)])

    def test_nobody_owing_gives_an_empty_list(self):
        self.make_debt("Ada", 0)
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_the_fines_command_lists_the_debts(self):
        self.make_debt("Ada", 100)
        self.make_debt("Bob", 300)
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  Bob  300", "1  Ada  100"])

    def test_the_fines_command_says_no_fines(self):
        self.make_debt("Ada", 0)
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_the_members_command_shows_what_a_member_owes(self):
        self.make_debt("Ada", 100)
        self.make_debt("Bob", 0)
        _, lines = run_cli("members")
        self.assertIn("1  Ada owes 100", lines)
        self.assertNotIn("owes", next(l for l in lines if l.startswith("2  ")))


class TestPayCommand(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = models.add_member("Ada")
        self.member.owes = 100

    def test_pay_prints_what_is_left(self):
        code, lines = run_cli("pay", "1", "40")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member 1 owes 60"])

    def test_pay_prints_the_http_message_and_returns_1_when_refused(self):
        code, lines = run_cli("pay", "1", "101")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        code, lines = run_cli("pay", "1", "2.5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])
        code, lines = run_cli("pay", "9", "1")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])
        self.assertEqual(self.member.owes, 100)


if __name__ == "__main__":
    unittest.main()
