import io
import unittest

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book["id"]


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend_on(book_id, member_id, day):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": day})


def give_back_on(book_id, day=None):
    body = {"book_id": book_id}
    if day is not None:
        body["on"] = day
    return server.dispatch("POST", "/returns", body)


def pay(member_id, amount):
    return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestLateReturns(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id = add_book()
        self.member_id = add_member()
        lend_on(self.book_id, self.member_id, "2026-12-01")  # due 2026-12-15

    def test_a_return_on_time_has_no_fine(self):
        status, data = give_back_on(self.book_id, "2026-12-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(server.dispatch("GET", "/members")[1][0]["owes"], 0)

    def test_a_late_return_costs_fine_per_day(self):
        status, data = give_back_on(self.book_id, "2026-12-18")  # 3 days late
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["fine"], 3 * config.FINE_PER_DAY)
        member = server.dispatch("GET", "/members")[1][0]
        self.assertEqual(member["owes"], 3 * config.FINE_PER_DAY)

    def test_the_fine_is_capped_at_max_fine(self):
        status, data = give_back_on(self.book_id, "2027-06-01")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(models.find_member(self.member_id).owes, config.MAX_FINE)

    def test_a_return_without_on_is_today(self):
        status, data = give_back_on(self.book_id)
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], models.fine_for(
            models.Loan(self.book_id, self.member_id, "2026-12-01", "2026-12-15"),
            models.parse_date(models.today())))

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        for bad in ["2026-02-30", "tomorrow", 20261218, "2026/12/18"]:
            status, data = give_back_on(self.book_id, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertEqual(len(models.LOANS), 1)
        self.assertEqual(models.find_member(self.member_id).owes, 0)

    def test_returning_a_book_that_is_not_out_is_404(self):
        status, data = give_back_on(self.book_id + 50, "2026-12-18")
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_fine_per_day_and_max_are_read_when_used(self):
        old = config.FINE_PER_DAY
        config.FINE_PER_DAY = 100
        try:
            _, data = give_back_on(self.book_id, "2026-12-17")  # 2 days late
        finally:
            config.FINE_PER_DAY = old
        self.assertEqual(data["fine"], 200)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book_id = add_book()
        self.member_id = add_member()
        lend_on(self.book_id, self.member_id, "2026-12-01")
        give_back_on(self.book_id, "2026-12-18")  # owes 75

    def test_a_payment_takes_off_what_the_member_owes(self):
        status, member = pay(self.member_id, 25)
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], self.member_id)
        self.assertEqual(member["owes"], 50)

    def test_paying_all_clears_the_debt(self):
        status, member = pay(self.member_id, 75)
        self.assertEqual(status, 200)
        self.assertEqual(member["owes"], 0)

    def test_no_such_member_is_404(self):
        status, data = pay(self.member_id + 50, 25)
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_the_amount_must_be_a_whole_number_above_0(self):
        for bad in [0, -5, 2.5, "10", None, True, ""]:
            status, data = pay(self.member_id, bad)
            self.assertEqual(status, 400, repr(bad))
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(models.find_member(self.member_id).owes, 75)

    def test_more_than_the_member_owes_is_400(self):
        status, data = pay(self.member_id, 76)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(models.find_member(self.member_id).owes, 75)


class TestFines(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = add_member("Ada")
        self.bob = add_member("Bob")
        self.cy = add_member("Cy")

    def owe(self, member_id, cents):
        models.find_member(member_id).owes = cents

    def test_a_new_member_owes_0(self):
        _, members = server.dispatch("GET", "/members")
        self.assertEqual([m["owes"] for m in members], [0, 0, 0])

    def test_fines_lists_the_debtors_most_first_then_by_id(self):
        self.owe(self.ada, 100)
        self.owe(self.bob, 300)
        self.owe(self.cy, 100)
        status, fines = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(f["member_id"], f["name"], f["owes"]) for f in fines],
            [(self.bob, "Bob", 300), (self.ada, "Ada", 100), (self.cy, "Cy", 100)])

    def test_members_who_owe_nothing_are_left_out_of_fines(self):
        self.owe(self.ada, 40)
        _, fines = server.dispatch("GET", "/fines")
        self.assertEqual([f["member_id"] for f in fines], [self.ada])

    def test_fines_is_empty_when_nobody_owes(self):
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = add_member("Ada")
        self.bob = add_member("Bob")
        self.book_id = add_book()
        lend_on(self.book_id, self.ada, "2026-12-01")
        give_back_on(self.book_id, "2026-12-18")  # Ada owes 75

    def test_members_marks_who_owes(self):
        code, lines = run_cli("members")
        self.assertEqual(code, 0)
        self.assertIn("%d  Ada owes 75" % self.ada, lines)
        self.assertIn("%d  Bob" % self.bob, lines)

    def test_fines_prints_the_debtors(self):
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ada  75" % self.ada])

    def test_fines_says_when_nobody_owes(self):
        run_cli("pay", str(self.ada), "75")
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_pay_prints_what_is_left(self):
        code, lines = run_cli("pay", str(self.ada), "25")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 50" % self.ada])

    def test_pay_prints_the_error_and_returns_1(self):
        code, lines = run_cli("pay", str(self.ada), "100")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        code, lines = run_cli("pay", str(self.ada + 50), "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])
        code, lines = run_cli("pay", str(self.ada), "abc")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_the_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.startswith("  fines:") for line in lines))
        self.assertTrue(any(line.startswith("  pay:") for line in lines))


if __name__ == "__main__":
    unittest.main()
