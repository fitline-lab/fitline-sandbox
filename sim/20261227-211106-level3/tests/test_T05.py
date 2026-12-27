import datetime
import io
import unittest

from shelf import cli, config, models, server


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def make_book():
    _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
    return book["id"]


def lend_to(member_id, on):
    """Lend a new book to the member on the day on (YYYY-MM-DD); return the book id."""
    book_id = make_book()
    status, _ = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id, "on": on})
    assert status == 201
    return book_id


def give_back(book_id, on=None):
    body = {"book_id": book_id}
    if on is not None:
        body["on"] = on
    return server.dispatch("POST", "/returns", body)


def owes(member_id):
    _, members = server.dispatch("GET", "/members")
    return next(m["owes"] for m in members if m["id"] == member_id)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineOnReturn(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_return_on_the_due_day_has_no_fine(self):
        member = make_member()
        book = lend_to(member, "2026-12-01")  # due 2026-12-15
        status, data = give_back(book, "2026-12-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(owes(member), 0)

    def test_a_late_return_fines_per_day_after_the_due_day(self):
        member = make_member()
        book = lend_to(member, "2026-12-01")  # due 2026-12-15
        status, data = give_back(book, "2026-12-18")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(owes(member), 3 * config.FINE_PER_DAY)

    def test_the_fine_is_capped_at_max_fine(self):
        member = make_member()
        book = lend_to(member, "2026-01-01")  # due 2026-01-15, far in the past
        _, data = give_back(book, "2026-12-27")
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(owes(member), config.MAX_FINE)

    def test_the_fine_per_day_and_cap_are_read_when_used(self):
        member = make_member()
        book = lend_to(member, "2026-12-01")
        old_day, old_max = config.FINE_PER_DAY, config.MAX_FINE
        config.FINE_PER_DAY, config.MAX_FINE = 10, 15
        try:
            _, data = give_back(book, "2026-12-20")  # 5 days late
        finally:
            config.FINE_PER_DAY, config.MAX_FINE = old_day, old_max
        self.assertEqual(data["fine"], 15)

    def test_on_defaults_to_today(self):
        member = make_member()
        book = lend_to(member, (datetime.date.today() - datetime.timedelta(days=20)).isoformat())
        _, data = give_back(book)
        self.assertEqual(data["fine"], 6 * config.FINE_PER_DAY)

    def test_a_null_on_means_today(self):
        member = make_member()
        lent = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        book = lend_to(member, lent)
        status, data = server.dispatch("POST", "/returns", {"book_id": book, "on": None})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 16 * config.FINE_PER_DAY)  # due 16 days ago

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        member = make_member()
        book = lend_to(member, "2026-12-01")
        for bad in ["2026-13-01", "2026-12-1", "27 Dec 2026", 20261227]:
            self.assertEqual(
                give_back(book, bad),
                (400, {"error": "on must be a date, YYYY-MM-DD"}),
            )
        self.assertIsNotNone(models.find_loan(book))
        self.assertEqual(owes(member), 0)

    def test_a_fine_adds_to_what_the_member_owes(self):
        member = make_member()
        first = lend_to(member, "2026-12-01")
        second = lend_to(member, "2026-12-01")
        give_back(first, "2026-12-16")
        give_back(second, "2026-12-17")
        self.assertEqual(owes(member), 3 * config.FINE_PER_DAY)

    def test_returning_a_book_not_out_is_still_404(self):
        self.assertEqual(
            give_back(make_book()),
            (404, {"error": "the book is not out"}),
        )


class TestMemberOwes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_0(self):
        status, data = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(status, 201)
        self.assertEqual(data["owes"], 0)

    def test_every_member_object_has_owes(self):
        make_member()
        _, data = server.dispatch("GET", "/members")
        self.assertEqual(data[0]["owes"], 0)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owing_member(self, cents):
        """A member who owes exactly cents."""
        member = make_member()
        models.find_member(member).owes = cents
        return member

    def test_a_payment_takes_the_amount_off_what_is_owed(self):
        member = self.owing_member(100)
        status, data = server.dispatch("POST", "/payments", {"member_id": member, "amount": 40})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], member)
        self.assertEqual(data["owes"], 60)
        self.assertEqual(owes(member), 60)

    def test_paying_all_of_it_is_allowed(self):
        member = self.owing_member(100)
        status, data = server.dispatch("POST", "/payments", {"member_id": member, "amount": 100})
        self.assertEqual((status, data["owes"]), (200, 0))

    def test_no_such_member_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/payments", {"member_id": 99, "amount": 5}),
            (404, {"error": "no such member"}),
        )

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        member = self.owing_member(100)
        for bad in [0, -5, 1.5, 2.0, "5", None, True]:
            self.assertEqual(
                server.dispatch("POST", "/payments", {"member_id": member, "amount": bad}),
                (400, {"error": "amount must be a whole number above 0"}),
            )
        self.assertEqual(owes(member), 100)

    def test_more_than_is_owed_is_400_and_changes_nothing(self):
        member = self.owing_member(100)
        self.assertEqual(
            server.dispatch("POST", "/payments", {"member_id": member, "amount": 101}),
            (400, {"error": "that is more than the member owes"}),
        )
        self.assertEqual(owes(member), 100)

    def test_a_part_payment_after_a_late_return_leaves_the_rest(self):
        member = make_member()
        book = lend_to(member, "2026-12-01")
        give_back(book, "2026-12-17")  # 2 days late
        server.dispatch("POST", "/payments", {"member_id": member, "amount": 20})
        self.assertEqual(owes(member), 2 * config.FINE_PER_DAY - 20)


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owing(self, name, cents):
        member = make_member(name)
        models.find_member(member).owes = cents
        return member

    def test_fines_lists_only_members_who_owe_most_first_then_by_id(self):
        low = self.owing("Low", 50)
        none = make_member("Nobody")
        high = self.owing("High", 300)
        tie = self.owing("Tie", 50)
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(item["member_id"], item["name"], item["owes"]) for item in data],
            [(high, "High", 300), (low, "Low", 50), (tie, "Tie", 50)],
        )
        self.assertNotIn(none, [item["member_id"] for item in data])

    def test_fines_is_empty_when_nobody_owes(self):
        make_member()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_prints_each_member_who_owes(self):
        ada = make_member("Ada")
        bob = make_member("Bob")
        models.find_member(ada).owes = 100
        models.find_member(bob).owes = 250
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Bob  250" % bob, "%d  Ada  100" % ada])

    def test_fines_says_when_there_are_none(self):
        make_member()
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_members_marks_a_member_who_owes(self):
        ada = make_member("Ada")
        models.find_member(ada).owes = 100
        make_member("Bob")
        _, lines = run_cli("members")
        ada_line = next(line for line in lines if line.startswith("%d  Ada" % ada))
        self.assertTrue(ada_line.endswith(" owes 100"), ada_line)
        bob_line = next(line for line in lines if "Bob" in line)
        self.assertNotIn("owes", bob_line)

    def test_pay_prints_what_is_left(self):
        ada = make_member("Ada")
        models.find_member(ada).owes = 100
        code, lines = run_cli("pay", str(ada), "30")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 70" % ada])

    def test_pay_with_a_bad_amount_returns_1_with_the_message(self):
        ada = make_member("Ada")
        models.find_member(ada).owes = 100
        code, lines = run_cli("pay", str(ada), "500")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        code, lines = run_cli("pay", str(ada), "lots")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_pay_for_no_such_member_returns_1(self):
        code, lines = run_cli("pay", "99", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_the_help_lists_the_new_commands(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("fines", text)
        self.assertIn("pay", text)
