import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def lend(book_title="Dune", member="Ada", on="2026-03-01"):
    """Add a book and a member, lend the book on day on. Return (book_id, member_id)."""
    _, book = server.dispatch("POST", "/books", {"title": book_title, "author": "X"})
    _, person = server.dispatch("POST", "/members", {"name": member})
    status, loan = server.dispatch(
        "POST", "/loans", {"book_id": book["id"], "member_id": person["id"], "on": on},
    )
    assert status == 201, loan
    return book["id"], person["id"]


def member_owes(member_id):
    rows = server.dispatch("GET", "/members")[1]
    return next(m["owes"] for m in rows if m["id"] == member_id)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestFineOnReturn(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_member_owes_nothing(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(member["owes"], 0)
        self.assertEqual(member_owes(member["id"]), 0)

    def test_a_return_on_the_due_day_has_no_fine(self):
        book_id, member_id = lend(on="2026-03-01")  # due 2026-03-15
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-03-15"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], 0)
        self.assertEqual(member_owes(member_id), 0)

    def test_a_late_return_costs_a_fine_per_day(self):
        book_id, member_id = lend(on="2026-03-01")  # due 2026-03-15
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-03-18"})
        self.assertEqual(status, 200)
        self.assertEqual(answer["book_id"], book_id)
        self.assertEqual(answer["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(member_owes(member_id), 3 * config.FINE_PER_DAY)

    def test_the_fine_is_at_most_max_fine(self):
        book_id, member_id = lend(on="2026-03-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2027-03-01"})
        self.assertEqual(answer["fine"], config.MAX_FINE)
        self.assertEqual(member_owes(member_id), config.MAX_FINE)

    def test_a_return_is_today_by_default(self):
        book_id, member_id = lend(on="2000-01-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(answer["fine"], config.MAX_FINE)

    def test_the_fine_is_read_from_config(self):
        book_id, member_id = lend(on="2026-03-01")
        with mock.patch.object(config, "FINE_PER_DAY", 10), mock.patch.object(config, "MAX_FINE", 500):
            answer = server.dispatch("POST", "/returns", {"book_id": book_id, "on": "2026-03-20"})[1]
        self.assertEqual(answer["fine"], 50)
        self.assertEqual(member_owes(member_id), 50)

    def test_fines_add_up_over_returns(self):
        book_a, member_id = lend("A", on="2026-03-01")
        _, book_b_info = server.dispatch("POST", "/books", {"title": "B", "author": "X"})
        server.dispatch("POST", "/loans", {"book_id": book_b_info["id"], "member_id": member_id, "on": "2026-03-01"})
        server.dispatch("POST", "/returns", {"book_id": book_a, "on": "2026-03-16"})   # 1 day late
        server.dispatch("POST", "/returns", {"book_id": book_b_info["id"], "on": "2026-03-17"})  # 2 days
        self.assertEqual(member_owes(member_id), 3 * config.FINE_PER_DAY)

    def test_a_bad_on_is_400_and_the_book_stays_lent(self):
        book_id, member_id = lend(on="2026-03-01")
        for bad in ["2026-02-30", "tomorrow", 20260318, ""]:
            status, data = server.dispatch("POST", "/returns", {"book_id": book_id, "on": bad})
            self.assertEqual((status, data), (400, {"error": "on must be a date, YYYY-MM-DD"}), bad)
        self.assertIsNotNone(models.find_loan(book_id))
        self.assertEqual(member_owes(member_id), 0)


class TestPayments(unittest.TestCase):
    def setUp(self):
        models.reset()

    def owing_member(self, owes_days=4):
        """A member who owes owes_days * FINE_PER_DAY cents, from a late return. Return the member id."""
        book_id, member_id = lend(on="2026-03-01")  # due 2026-03-15
        late_day = datetime.date(2026, 3, 15) + datetime.timedelta(days=owes_days)
        server.dispatch("POST", "/returns", {"book_id": book_id, "on": late_day.isoformat()})
        return member_id

    def test_a_payment_takes_the_amount_off(self):
        member_id = self.owing_member(4)
        status, member = server.dispatch("POST", "/payments", {"member_id": member_id, "amount": 30})
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], member_id)
        self.assertEqual(member["owes"], 4 * config.FINE_PER_DAY - 30)
        self.assertEqual(member_owes(member_id), 4 * config.FINE_PER_DAY - 30)

    def test_paying_all_of_it_is_allowed(self):
        member_id = self.owing_member(4)
        status, member = server.dispatch(
            "POST", "/payments", {"member_id": member_id, "amount": 4 * config.FINE_PER_DAY},
        )
        self.assertEqual((status, member["owes"]), (200, 0))

    def test_no_such_member_is_404(self):
        status, data = server.dispatch("POST", "/payments", {"member_id": 99, "amount": 5})
        self.assertEqual((status, data), (404, {"error": "no such member"}))

    def test_a_bad_amount_is_400(self):
        member_id = self.owing_member(4)
        for bad in [0, -5, 1.5, "10", None, True]:
            status, data = server.dispatch("POST", "/payments", {"member_id": member_id, "amount": bad})
            self.assertEqual((status, data), (400, {"error": "amount must be a whole number above 0"}), bad)
        self.assertEqual(member_owes(member_id), 4 * config.FINE_PER_DAY)

    def test_more_than_is_owed_is_400(self):
        member_id = self.owing_member(4)
        status, data = server.dispatch(
            "POST", "/payments", {"member_id": member_id, "amount": 4 * config.FINE_PER_DAY + 1},
        )
        self.assertEqual((status, data), (400, {"error": "that is more than the member owes"}))
        self.assertEqual(member_owes(member_id), 4 * config.FINE_PER_DAY)

    def test_paying_with_nothing_owed_is_400(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, data = server.dispatch("POST", "/payments", {"member_id": member["id"], "amount": 1})
        self.assertEqual((status, data), (400, {"error": "that is more than the member owes"}))


class TestFinesList(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_fines_lists_debtors_most_first_then_by_id(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, bob = server.dispatch("POST", "/members", {"name": "Bob"})
        _, cy = server.dispatch("POST", "/members", {"name": "Cy"})
        _, dee = server.dispatch("POST", "/members", {"name": "Dee"})
        models.find_member(ada["id"]).owes = 100
        models.find_member(bob["id"]).owes = 300
        models.find_member(cy["id"]).owes = 100
        status, rows = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual([r["member_id"] for r in rows], [bob["id"], ada["id"], cy["id"]])
        self.assertEqual(rows[0], {"member_id": bob["id"], "name": "Bob", "owes": 300})
        self.assertNotIn(dee["id"], [r["member_id"] for r in rows])

    def test_fines_is_empty_when_nobody_owes(self):
        server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_members_shows_what_a_member_owes(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, bob = server.dispatch("POST", "/members", {"name": "Bob"})
        models.find_member(ada["id"]).owes = 100
        _, lines = run_cli("members")
        self.assertIn("%d  Ada owes 100" % ada["id"], lines)
        bob_line = next(line for line in lines if line.startswith("%d  Bob" % bob["id"]))
        self.assertNotIn("owes", bob_line)

    def test_fines_prints_the_debtors(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, bob = server.dispatch("POST", "/members", {"name": "Bob"})
        models.find_member(ada["id"]).owes = 100
        models.find_member(bob["id"]).owes = 250
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Bob  250" % bob["id"], "%d  Ada  100" % ada["id"]])

    def test_fines_says_so_when_nobody_owes(self):
        server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(run_cli("fines"), (0, ["no fines"]))

    def test_pay_prints_what_is_left(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        models.find_member(ada["id"]).owes = 100
        code, lines = run_cli("pay", str(ada["id"]), "40")
        self.assertEqual((code, lines), (0, ["member %d owes 60" % ada["id"]]))
        self.assertEqual(models.find_member(ada["id"]).owes, 60)

    def test_pay_failures_print_the_message_and_return_1(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        models.find_member(ada["id"]).owes = 100
        self.assertEqual(run_cli("pay", "99", "5"), (1, ["no such member"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "0"), (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "1.5"), (1, ["amount must be a whole number above 0"]))
        self.assertEqual(run_cli("pay", str(ada["id"]), "101"), (1, ["that is more than the member owes"]))
        self.assertEqual(models.find_member(ada["id"]).owes, 100)

    def test_pay_needs_a_member_and_an_amount(self):
        code, lines = run_cli("pay", "1")
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)

    def test_fines_and_pay_have_help_text(self):
        for name in ["fines", "pay"]:
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
