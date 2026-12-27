"""Fines for late returns, payments and the fines list."""

import io
import unittest

from shelf import cli, config, models, server


class Base(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.other = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, book, member, on="2026-01-01"):
        return server.dispatch("POST", "/loans",
                               {"book_id": book["id"], "member_id": member["id"], "on": on})

    def give_back(self, book, on=None):
        body = {"book_id": book["id"]}
        if on is not None:
            body["on"] = on
        return server.dispatch("POST", "/returns", body)

    def owes_of(self, member_id):
        _, members = server.dispatch("GET", "/members", None)
        return next(m for m in members if m["id"] == member_id)["owes"]

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()


class ReturnFines(Base):
    def test_on_time_return_has_no_fine(self):
        self.lend(self.book, self.member)  # due 2026-01-15
        status, data = self.give_back(self.book, "2026-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(self.owes_of(self.member["id"]), 0)

    def test_late_return_fines_per_day_after_the_due_day(self):
        self.lend(self.book, self.member)  # due 2026-01-15
        status, data = self.give_back(self.book, "2026-01-20")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(self.owes_of(self.member["id"]), 5 * config.FINE_PER_DAY)

    def test_fine_is_capped_at_max_fine(self):
        self.lend(self.book, self.member)
        status, data = self.give_back(self.book, "2026-06-01")
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(self.owes_of(self.member["id"]), config.MAX_FINE)

    def test_fines_add_up_over_returns(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-16")  # 1 day late
        self.lend(self.other, self.member)
        self.give_back(self.other, "2026-01-18")  # 3 days late (due 2026-01-15)
        expected = (1 + 3) * config.FINE_PER_DAY
        self.assertEqual(self.owes_of(self.member["id"]), expected)

    def test_bad_on_is_refused_and_the_book_stays_lent(self):
        self.lend(self.book, self.member)
        status, data = self.give_back(self.book, "2026-13-01")
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "on must be a date, YYYY-MM-DD")
        self.assertTrue(models.is_out(self.book["id"]))
        self.assertEqual(self.owes_of(self.member["id"]), 0)

    def test_no_on_means_today(self):
        self.lend(self.book, self.member)
        status, data = self.give_back(self.book)
        self.assertEqual(status, 200)
        self.assertIn("fine", data)


class Payments(Base):
    def owe(self, on="2026-01-20"):
        self.lend(self.book, self.member)
        self.give_back(self.book, on)  # 5 days late: 125 cents

    def pay(self, member_id, amount):
        return server.dispatch("POST", "/payments", {"member_id": member_id, "amount": amount})

    def test_new_member_owes_0(self):
        self.assertEqual(self.owes_of(self.member["id"]), 0)

    def test_payment_takes_off_what_is_owed(self):
        self.owe()
        status, data = self.pay(self.member["id"], 25)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.member["id"])
        self.assertEqual(data["owes"], 100)
        self.assertEqual(self.owes_of(self.member["id"]), 100)

    def test_no_such_member(self):
        status, data = self.pay(999, 5)
        self.assertEqual((status, data), (404, {"error": "no such member"}))

    def test_amount_must_be_a_whole_number_above_0(self):
        self.owe()
        for amount in (0, -5, 1.5, "5", None, True):
            status, data = self.pay(self.member["id"], amount)
            self.assertEqual(status, 400, amount)
            self.assertEqual(data, {"error": "amount must be a whole number above 0"})

    def test_more_than_owed_is_refused(self):
        self.owe()
        status, data = self.pay(self.member["id"], 126)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "that is more than the member owes"})
        self.assertEqual(self.owes_of(self.member["id"]), 125)

    def test_paying_all_of_it_leaves_0(self):
        self.owe()
        status, data = self.pay(self.member["id"], 125)
        self.assertEqual(status, 200)
        self.assertEqual(data["owes"], 0)


class FinesList(Base):
    def test_no_fines_is_an_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/fines", None), (200, []))

    def test_fines_most_first_equal_ones_by_id(self):
        _, ben = server.dispatch("POST", "/members", {"name": "Ben"})
        _, cy = server.dispatch("POST", "/members", {"name": "Cy"})
        # Ada 5 days late, Ben 2 days, Cy 5 days (equal to Ada).
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-20")
        self.lend(self.other, ben)
        self.give_back(self.other, "2026-01-17")
        self.lend(self.book, cy)
        self.give_back(self.book, "2026-01-20")
        status, rows = server.dispatch("GET", "/fines", None)
        self.assertEqual(status, 200)
        self.assertEqual([(r["member_id"], r["name"], r["owes"]) for r in rows],
                         [(self.member["id"], "Ada", 125), (cy["id"], "Cy", 125),
                          (ben["id"], "Ben", 50)])

    def test_members_who_paid_all_are_not_listed(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-16")
        server.dispatch("POST", "/payments", {"member_id": self.member["id"], "amount": 25})
        self.assertEqual(server.dispatch("GET", "/fines", None), (200, []))


class CommandLine(Base):
    def test_fines_command_says_no_fines(self):
        code, lines = self.run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_fines_command_lines(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-20")
        code, lines = self.run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Ada  125" % self.member["id"]])

    def test_members_line_ends_with_what_is_owed(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-20")
        _, lines = self.run_cli("members")
        ada = next(line for line in lines if line.startswith("%d  Ada" % self.member["id"]))
        self.assertTrue(ada.endswith(" owes 125"), ada)

    def test_pay_command_prints_what_is_left(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-20")
        code, lines = self.run_cli("pay", str(self.member["id"]), "25")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 100" % self.member["id"]])

    def test_pay_command_prints_the_error_and_returns_1(self):
        self.lend(self.book, self.member)
        self.give_back(self.book, "2026-01-20")
        code, lines = self.run_cli("pay", str(self.member["id"]), "1000")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        code, lines = self.run_cli("pay", "999", "5")
        self.assertEqual((code, lines), (1, ["no such member"]))

    def test_new_commands_have_help_text(self):
        for name in ("fines", "pay"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
