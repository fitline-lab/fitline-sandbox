import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book_and_member(name="Ada"):
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    _, member = server.dispatch("POST", "/members", {"name": name})
    return book["id"], member["id"]


def lend_on(book_id, member_id, on):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def pay(member_id, amount):
    return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineForReturn(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book, self.member = add_book_and_member()
        # Lent 2026-01-01, due 2026-01-15 (LOAN_DAYS is 14).
        lend_on(self.book, self.member, "2026-01-01")

    def test_a_return_on_the_due_day_is_not_late(self):
        status, data = give_back(self.book, "2026-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(models.find_member(self.member).owes, 0)

    def test_each_day_after_the_due_day_costs_fine_per_day(self):
        status, data = give_back(self.book, "2026-01-20")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(models.find_member(self.member).owes, 5 * config.FINE_PER_DAY)

    def test_the_fine_is_capped_at_max_fine(self):
        status, data = give_back(self.book, "2027-01-01")
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(models.find_member(self.member).owes, config.MAX_FINE)

    def test_the_settings_are_read_when_used(self):
        with mock.patch.object(config, "FINE_PER_DAY", 10), \
                mock.patch.object(config, "MAX_FINE", 30):
            status, data = give_back(self.book, "2026-01-20")
        self.assertEqual(data["fine"], 30)

    def test_the_answer_keeps_the_loan_fields(self):
        _, data = give_back(self.book, "2026-01-20")
        self.assertEqual(data["book_id"], self.book)
        self.assertEqual(data["member_id"], self.member)
        self.assertEqual(data["due"], "2026-01-15")

    def test_the_fines_add_up_over_returns(self):
        book2, _ = add_book_and_member("Bo")
        lend_on(book2, self.member, "2026-01-01")
        give_back(self.book, "2026-01-16")
        give_back(book2, "2026-01-17")
        self.assertEqual(models.find_member(self.member).owes, 3 * config.FINE_PER_DAY)

    def test_the_return_day_defaults_to_today(self):
        # Due 2026-01-15 and returned today, so the fine is the most it can be.
        status, data = server.dispatch("POST", "/returns", {"book_id": self.book})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(models.find_member(self.member).owes, config.MAX_FINE)

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        for bad in ("2026-02-30", "yesterday", 20260101, ""):
            status, data = give_back(self.book, bad)
            self.assertEqual(status, 400)
            self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertIsNotNone(models.find_loan(self.book))
        self.assertEqual(models.find_member(self.member).owes, 0)

    def test_a_book_not_out_is_still_404(self):
        status, data = give_back(self.book + 99, "2026-01-20")
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "the book is not out")


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_nothing(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(member["owes"], 0)
        status, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 0)

    def test_owes_shows_the_fine(self):
        book, member = add_book_and_member()
        lend_on(book, member, "2026-01-01")
        give_back(book, "2026-01-20")
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 5 * config.FINE_PER_DAY)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book, self.member = add_book_and_member()
        lend_on(self.book, self.member, "2026-01-01")
        give_back(self.book, "2026-01-20")  # owes 125

    def test_a_payment_takes_the_amount_off(self):
        status, data = pay(self.member, 25)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member)
        self.assertEqual(data["owes"], 100)
        self.assertEqual(models.find_member(self.member).owes, 100)

    def test_paying_all_of_it_leaves_nothing(self):
        status, data = pay(self.member, 125)
        self.assertEqual((status, data["owes"]), (200, 0))

    def test_no_such_member_is_404(self):
        status, data = pay(self.member + 99, 10)
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_a_missing_member_id_is_404(self):
        status, data = server.dispatch("POST", "/payments", {"amount": 10})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        for bad in (0, -5, 2.5, "10", True, None):
            status, data = pay(self.member, bad)
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(models.find_member(self.member).owes, 125)

    def test_more_than_the_member_owes_is_400(self):
        status, data = pay(self.member, 126)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(models.find_member(self.member).owes, 125)

    def test_a_member_who_owes_nothing_cannot_pay(self):
        _, other = add_book_and_member("Bo")
        status, data = pay(other, 1)
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "that is more than the member owes")


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def fine(self, member_id, owes):
        models.find_member(member_id).owes = owes

    def test_no_fines_is_an_empty_list(self):
        models.add_member("Ada")
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual((status, data), (200, []))

    def test_lists_only_members_who_owe_most_first_equal_ones_by_id(self):
        ada = models.add_member("Ada").id
        bo = models.add_member("Bo").id
        cy = models.add_member("Cy").id
        dee = models.add_member("Dee").id
        self.fine(ada, 100)
        self.fine(bo, 300)
        self.fine(cy, 100)
        self.fine(dee, 0)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(f["member_id"], f["name"], f["owes"]) for f in data],
            [(bo, "Bo", 300), (ada, "Ada", 100), (cy, "Cy", 100)],
        )


class TestFinesCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_fines(self):
        models.add_member("Ada")
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_prints_id_name_and_owes_most_first(self):
        ada = models.add_member("Ada").id
        bo = models.add_member("Bo").id
        models.find_member(ada).owes = 100
        models.find_member(bo).owes = 300
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Bo  300" % bo, "%d  Ada  100" % ada])


class TestMembersCommandOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_member_who_owes_ends_with_owes(self):
        ada = models.add_member("Ada").id
        models.add_member("Bo")
        models.find_member(ada).owes = 100
        _, lines = run_cli("members")
        self.assertTrue(lines[0].endswith(" owes 100"), lines[0])
        self.assertEqual(lines[0].split(" owes ")[0], "%d  Ada" % ada)
        self.assertNotIn("owes", lines[1])


class TestPayCommand(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.ada = models.add_member("Ada").id
        models.find_member(self.ada).owes = 100

    def test_prints_what_is_left(self):
        code, lines = run_cli("pay", str(self.ada), "40")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 60" % self.ada])
        self.assertEqual(models.find_member(self.ada).owes, 60)

    def test_a_message_from_the_payment_returns_1(self):
        code, lines = run_cli("pay", str(self.ada), "101")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])

    def test_no_such_member_returns_1(self):
        code, lines = run_cli("pay", str(self.ada + 5), "10")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_a_bad_amount_returns_1(self):
        code, lines = run_cli("pay", str(self.ada), "ten")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_the_usage_needs_two_words(self):
        code, lines = run_cli("pay", str(self.ada))
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)

    def test_every_command_has_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("pay:") for line in lines))
        self.assertTrue(any(line.strip().startswith("fines:") for line in lines))


if __name__ == "__main__":
    unittest.main()
