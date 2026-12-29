import io
import unittest

from shelf import config, cli, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend_book(book_id, member_id, on):
    status, _ = server.dispatch("POST", "/loans",
                                {"book_id": book_id, "member_id": member_id, "on": on})
    assert status == 201, status


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book["id"]


class TestFineForLateReturns(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_settings_are_in_the_loans_part(self):
        self.assertEqual(config.FINE_PER_DAY, 25)
        self.assertEqual(config.MAX_FINE, 1000)

    def test_on_time_return_has_no_fine(self):
        book = new_book()
        member = new_member()
        lend_book(book, member, "2026-01-01")  # due 2026-01-15
        status, data = server.dispatch("POST", "/returns", {"book_id": book, "on": "2026-01-15"})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 0)

    def test_fine_is_per_day_after_the_due_day(self):
        book = new_book()
        member = new_member()
        lend_book(book, member, "2026-01-01")  # due 2026-01-15
        status, data = server.dispatch("POST", "/returns", {"book_id": book, "on": "2026-01-20"})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(data["book_id"], book)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 5 * config.FINE_PER_DAY)

    def test_fine_is_capped_at_max_fine(self):
        book = new_book()
        member = new_member()
        lend_book(book, member, "2026-01-01")
        status, data = server.dispatch("POST", "/returns", {"book_id": book, "on": "2030-01-01"})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.MAX_FINE)

    def test_fine_uses_the_settings_when_read(self):
        old_per_day, old_max = config.FINE_PER_DAY, config.MAX_FINE
        config.FINE_PER_DAY, config.MAX_FINE = 10, 30
        try:
            book = new_book()
            lend_book(book, new_member(), "2026-01-01")
            _, data = server.dispatch("POST", "/returns", {"book_id": book, "on": "2026-01-18"})
            self.assertEqual(data["fine"], 30)
        finally:
            config.FINE_PER_DAY, config.MAX_FINE = old_per_day, old_max

    def test_return_day_defaults_to_today(self):
        book = new_book()
        lend_book(book, new_member(), "2000-01-01")  # long overdue
        status, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], config.MAX_FINE)

    def test_bad_on_is_400_and_the_book_stays_lent(self):
        book = new_book()
        lend_book(book, new_member(), "2026-01-01")
        for bad in ("2026-02-30", "26-01-01", 20260101, ""):
            status, data = server.dispatch("POST", "/returns", {"book_id": book, "on": bad})
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "on must be a date, YYYY-MM-DD"})
        self.assertTrue(models.is_out(book))

    def test_returning_a_book_not_out_is_still_404(self):
        status, data = server.dispatch("POST", "/returns", {"book_id": 99})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "the book is not out"})

    def test_fines_add_up_for_one_member(self):
        member = new_member()
        first, second = new_book("A"), new_book("B")
        lend_book(first, member, "2026-01-01")
        lend_book(second, member, "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": first, "on": "2026-01-16"})
        server.dispatch("POST", "/returns", {"book_id": second, "on": "2026-01-17"})
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], 25 + 50)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.member = new_member()
        book = new_book()
        lend_book(book, self.member, "2026-01-01")
        server.dispatch("POST", "/returns", {"book_id": book, "on": "2026-01-20"})  # 125 owed

    def owes(self):
        _, members = server.dispatch("GET", "/members")
        return {m["id"]: m["owes"] for m in members}[self.member]

    def test_new_member_owes_0(self):
        other = new_member("Bob")
        self.assertEqual(
            {m["id"]: m["owes"] for m in server.dispatch("GET", "/members")[1]}[other], 0)

    def test_payment_takes_money_off_and_answers_the_member(self):
        status, data = server.dispatch("POST", "/payments",
                                       {"member_id": self.member, "amount": 100})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member)
        self.assertEqual(data["owes"], 25)
        self.assertEqual(self.owes(), 25)

    def test_no_such_member_is_404(self):
        status, data = server.dispatch("POST", "/payments", {"member_id": 99, "amount": 1})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_amount_must_be_a_whole_number_above_0(self):
        for bad in (0, -5, 1.5, "10", None, True):
            status, data = server.dispatch("POST", "/payments",
                                           {"member_id": self.member, "amount": bad})
            self.assertEqual(status, 400, bad)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})
        self.assertEqual(self.owes(), 125)

    def test_more_than_owed_is_400_and_changes_nothing(self):
        status, data = server.dispatch("POST", "/payments",
                                       {"member_id": self.member, "amount": 126})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(self.owes(), 125)

    def test_paying_exactly_what_is_owed(self):
        status, _ = server.dispatch("POST", "/payments",
                                    {"member_id": self.member, "amount": 125})
        self.assertEqual(status, 200)
        self.assertEqual(self.owes(), 0)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owe(self, member, cents):
        models.find_member(member).owes += cents

    def test_fines_lists_members_who_owe_most_first_equal_by_id(self):
        ada, bob, cy = new_member("Ada"), new_member("Bob"), new_member("Cy")
        new_member("Dee")
        self.owe(bob, 50)
        self.owe(ada, 50)
        self.owe(cy, 300)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(data, [
            {"member_id": cy, "name": "Cy", "owes": 300},
            {"member_id": ada, "name": "Ada", "owes": 50},
            {"member_id": bob, "name": "Bob", "owes": 50},
        ])

    def test_no_fines_is_an_empty_list(self):
        new_member()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))


class TestCommandsT05(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_command_lists_or_says_no_fines(self):
        self.assertEqual(run_cli("fines"), (0, ["no fines"]))
        ada, bob = new_member("Ada"), new_member("Bob")
        models.find_member(bob).owes = 100
        models.find_member(ada).owes = 25
        _, lines = run_cli("fines")
        self.assertEqual(lines, ["%d  Bob  100" % bob, "%d  Ada  25" % ada])

    def test_members_line_ends_with_owes_only_when_owing(self):
        ada = new_member("Ada")
        bob = new_member("Bob")
        models.find_member(ada).owes = 100
        _, lines = run_cli("members")
        self.assertEqual(lines[0], "%d  Ada owes 100" % ada)
        self.assertTrue(lines[1].startswith("%d  Bob" % bob))
        self.assertNotIn("owes", lines[1])

    def test_pay_prints_what_is_left(self):
        ada = new_member("Ada")
        models.find_member(ada).owes = 100
        self.assertEqual(run_cli("pay", str(ada), "40"), (0, ["member %d owes 60" % ada]))

    def test_pay_prints_the_error_and_returns_1(self):
        ada = new_member("Ada")
        models.find_member(ada).owes = 100
        self.assertEqual(run_cli("pay", "99", "1"), (1, ["no such member"]))
        self.assertEqual(run_cli("pay", str(ada), "0"),
                         (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", str(ada), "101"),
                         (1, ["that is more than the member owes"]))
        self.assertEqual(models.find_member(ada).owes, 100)

    def test_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("fines", text)
        self.assertIn("pay MEMBER_ID AMOUNT", text)


if __name__ == "__main__":
    unittest.main()
