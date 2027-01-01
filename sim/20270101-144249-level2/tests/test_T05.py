import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member, on="2027-01-01"):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": on})


def give_back(book, on=None):
    body = {"book_id": book["id"]}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def owing(member, cents):
    """Make the member owe cents, by a late return of a loan made for it."""
    book = new_book()
    lend(book, member, on="2027-01-01")  # due 2027-01-15
    status, data = give_back(book, on="2027-01-15")
    assert status == 200
    models.find_member(member["id"]).owes += cents
    return data


class TestFineForReturn(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()

    def test_on_the_due_day_there_is_no_fine(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        status, data = give_back(book, on="2027-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(models.find_member(self.member["id"]).owes, 0)

    def test_a_day_late_costs_fine_per_day(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        status, data = give_back(book, on="2027-01-16")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.FINE_PER_DAY)
        self.assertEqual(models.find_member(self.member["id"]).owes, config.FINE_PER_DAY)

    def test_the_fine_is_days_times_fine_per_day(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        self.assertEqual(give_back(book, on="2027-01-19")[1]["fine"], 4 * config.FINE_PER_DAY)

    def test_the_fine_is_at_most_max_fine(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        status, data = give_back(book, on="2027-12-31")
        self.assertEqual(data["fine"], config.MAX_FINE)

    def test_the_fine_is_read_when_used(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        with mock.patch.object(config, "FINE_PER_DAY", 10):
            self.assertEqual(give_back(book, on="2027-01-17")[1]["fine"], 20)

    def test_the_member_owes_the_fine_on_top(self):
        first, second = new_book(), new_book()
        lend(first, self.member, on="2027-01-01")
        lend(second, self.member, on="2027-01-01")
        give_back(first, on="2027-01-16")
        give_back(second, on="2027-01-17")
        self.assertEqual(models.find_member(self.member["id"]).owes, 3 * config.FINE_PER_DAY)

    def test_the_day_defaults_to_today(self):
        book = new_book()
        lend(book, self.member, on="2020-01-01")
        status, data = give_back(book)
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.MAX_FINE)

    def test_a_bad_day_is_400_and_the_book_stays_lent(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        status, data = give_back(book, on="2027-02-30")
        self.assertEqual((status, data["error"]), (400, "on must be a date, YYYY-MM-DD"))
        self.assertEqual(len(models.LOANS), 1)

    def test_return_of_a_book_not_out_is_still_404(self):
        self.assertEqual(give_back(new_book(), on="2027-01-01")[0], 404)

    def test_the_answer_keeps_the_loan_fields(self):
        book = new_book()
        lend(book, self.member, on="2027-01-01")
        _, data = give_back(book, on="2027-01-16")
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], self.member["id"])
        self.assertEqual(data["due"], "2027-01-15")


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_nothing(self):
        self.assertEqual(new_member()["owes"], 0)

    def test_members_list_shows_owes(self):
        member = new_member()
        owing(member, 100)
        _, listed = server.dispatch("GET", "/members")
        self.assertEqual(listed[0]["owes"], 100)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()
        owing(self.member, 100)

    def pay(self, amount, member_id=None):
        if member_id is None:
            member_id = self.member["id"]
        return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})

    def test_a_payment_takes_the_amount_off(self):
        status, data = self.pay(40)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member["id"])
        self.assertEqual(data["owes"], 60)

    def test_paying_all_clears_the_debt(self):
        self.assertEqual(self.pay(100)[1]["owes"], 0)

    def test_unknown_member_is_404(self):
        self.assertEqual(self.pay(10, member_id=99), (404, {"error": "no such member"}))

    def test_amount_must_be_a_whole_number_above_0(self):
        message = {"error": "amount must be a whole number above 0"}
        for amount in (0, -5, 2.5, "10", None, True):
            self.assertEqual(self.pay(amount), (400, message), amount)
        self.assertEqual(models.find_member(self.member["id"]).owes, 100)

    def test_more_than_owed_is_refused(self):
        self.assertEqual(self.pay(101), (400, {"error": "that is more than the member owes"}))
        self.assertEqual(models.find_member(self.member["id"]).owes, 100)


class TestFinesRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines_is_an_empty_list(self):
        new_member()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_fines_are_the_owing_members_most_first_then_by_id(self):
        ada, bob, cy = new_member("Ada"), new_member("Bob"), new_member("Cy")
        owing(ada, 50)
        owing(bob, 200)
        owing(cy, 50)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual([(f["member_id"], f["name"], f["owes"]) for f in data],
                         [(bob["id"], "Bob", 200), (ada["id"], "Ada", 50), (cy["id"], "Cy", 50)])

    def test_a_paid_member_leaves_the_list(self):
        ada = new_member()
        owing(ada, 30)
        server.dispatch("POST", "/payments", {"member_id": ada["id"], "amount": 30})
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))


class TestFineCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_prints_no_fines_when_none(self):
        new_member()
        self.assertEqual(run_cli("fines"), (0, ["no fines"]))

    def test_fines_prints_id_name_and_owes_most_first(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        owing(ada, 100)
        owing(bob, 300)
        _, lines = run_cli("fines")
        self.assertEqual(lines, ["%d  Bob  300" % bob["id"], "%d  Ada  100" % ada["id"]])

    def test_members_ends_the_line_of_a_member_who_owes(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        owing(ada, 100)
        _, lines = run_cli("members")
        self.assertEqual(lines[0], "1  Ada owes 100")
        self.assertTrue(lines[1].startswith("2  Bob"))
        self.assertFalse(lines[1].endswith("owes"))
        self.assertNotIn(" owes ", lines[1])

    def test_pay_prints_what_is_left(self):
        ada = new_member()
        owing(ada, 100)
        self.assertEqual(run_cli("pay", str(ada["id"]), "40"), (0, ["member %d owes 60" % ada["id"]]))

    def test_pay_prints_the_refusal_and_returns_1(self):
        ada = new_member()
        owing(ada, 100)
        self.assertEqual(run_cli("pay", str(ada["id"]), "500"),
                         (1, ["that is more than the member owes"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "0"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", "99", "5"), (1, ["no such member"]))

    def test_pay_needs_two_arguments(self):
        code, lines = run_cli("pay", "1")
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)

    def test_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("fines:") for line in lines))
        self.assertTrue(any(line.strip().startswith("pay:") for line in lines))


if __name__ == "__main__":
    unittest.main()
