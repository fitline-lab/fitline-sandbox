"""Fines for late returns, and payments."""

import datetime
import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class FineSetUp(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.book2 = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.member = server.dispatch("POST", "/members", {"name": "Ada"})

    def lend(self, book, member, on="2026-03-01"):
        status, loan = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": member["id"], "on": on}
        )
        self.assertEqual(status, 201)
        return loan

    def return_late(self, book, days):
        """Return the book `days` days after its due day; return the answer."""
        due = datetime.date.fromisoformat(models.find_loan(book["id"]).due)
        return server.dispatch(
            "POST", "/returns", {"book_id": book["id"], "on": (due + datetime.timedelta(days=days)).isoformat()}
        )

    def owes_of(self, member_id):
        _, members = server.dispatch("GET", "/members")
        return next(m for m in members if m["id"] == member_id)["owes"]

    def fine_ada(self, days=5):
        """Ada owes the fine of a book returned `days` days late; return the amount."""
        self.lend(self.book, self.member)
        status, answer = self.return_late(self.book, days)
        self.assertEqual(status, 200)
        return answer["fine"]


class TestFineOnReturn(FineSetUp):
    def test_a_late_return_costs_a_fine_per_day_late(self):
        self.lend(self.book, self.member)
        status, answer = self.return_late(self.book, 5)
        self.assertEqual(status, 200)
        self.assertEqual(answer["book_id"], self.book["id"])
        self.assertEqual(answer["fine"], 5 * config.FINE_PER_DAY)
        self.assertEqual(self.owes_of(self.member["id"]), 5 * config.FINE_PER_DAY)

    def test_returned_on_the_due_day_or_before_costs_nothing(self):
        loan = self.lend(self.book, self.member)
        due = datetime.date.fromisoformat(loan["due"])
        status, answer = server.dispatch(
            "POST", "/returns", {"book_id": self.book["id"], "on": due.isoformat()}
        )
        self.assertEqual((status, answer["fine"]), (200, 0))
        self.lend(self.book2, self.member)
        status, answer = server.dispatch(
            "POST", "/returns", {"book_id": self.book2["id"], "on": "2026-01-01"}
        )
        self.assertEqual((status, answer["fine"]), (200, 0))
        self.assertEqual(self.owes_of(self.member["id"]), 0)

    def test_the_fine_is_at_most_max_fine(self):
        self.lend(self.book, self.member)
        with mock.patch.object(config, "MAX_FINE", 60):
            status, answer = self.return_late(self.book, 5)
        self.assertEqual(answer["fine"], 60)
        self.assertEqual(self.owes_of(self.member["id"]), 60)

    def test_fine_per_day_is_read_when_used(self):
        self.lend(self.book, self.member)
        with mock.patch.object(config, "FINE_PER_DAY", 10):
            _, answer = self.return_late(self.book, 3)
        self.assertEqual(answer["fine"], 30)

    def test_fines_add_up_over_returns(self):
        self.fine_ada(2)
        self.lend(self.book2, self.member)
        _, answer = self.return_late(self.book2, 3)
        self.assertEqual(self.owes_of(self.member["id"]), 2 * 25 + 3 * 25)
        self.assertEqual(answer["fine"], 3 * config.FINE_PER_DAY)

    def test_a_bad_on_is_refused_and_the_book_stays_out(self):
        self.lend(self.book, self.member)
        for bad in ["2026-02-30", "tomorrow", "2026-1-5", 20260105]:
            status, answer = server.dispatch(
                "POST", "/returns", {"book_id": self.book["id"], "on": bad}
            )
            self.assertEqual(status, 400)
            self.assertEqual(answer["error"], "on must be a date, YYYY-MM-DD")
            self.assertIsNotNone(models.find_loan(self.book["id"]))
        self.assertEqual(self.owes_of(self.member["id"]), 0)

    def test_a_return_without_on_is_today(self):
        self.lend(self.book, self.member, on="2020-01-01")
        status, answer = server.dispatch("POST", "/returns", {"book_id": self.book["id"]})
        self.assertEqual(status, 200)
        self.assertGreater(answer["fine"], 0)
        self.assertEqual(self.owes_of(self.member["id"]), answer["fine"])


class TestMembersOwe(FineSetUp):
    def test_a_new_member_owes_nothing(self):
        status, member = server.dispatch("POST", "/members", {"name": "Bo"})
        self.assertEqual(status, 201)
        self.assertEqual(member["owes"], 0)

    def test_the_member_object_shows_what_is_owed(self):
        fine = self.fine_ada(5)
        _, members = server.dispatch("GET", "/members")
        self.assertEqual(members[0]["owes"], fine)


class TestPayments(FineSetUp):
    def test_a_payment_takes_off_what_is_owed(self):
        fine = self.fine_ada(5)
        status, member = server.dispatch(
            "POST", "/payments", {"member_id": self.member["id"], "amount": 50}
        )
        self.assertEqual(status, 200)
        self.assertEqual(member["id"], self.member["id"])
        self.assertEqual(member["owes"], fine - 50)
        self.assertEqual(self.owes_of(self.member["id"]), fine - 50)

    def test_paying_all_of_it_leaves_nothing(self):
        fine = self.fine_ada(5)
        status, member = server.dispatch(
            "POST", "/payments", {"member_id": self.member["id"], "amount": fine}
        )
        self.assertEqual((status, member["owes"]), (200, 0))

    def test_no_such_member_is_404(self):
        status, answer = server.dispatch("POST", "/payments", {"member_id": 999, "amount": 5})
        self.assertEqual(status, 404)
        self.assertEqual(answer, {"error": "no such member"})

    def test_an_amount_that_is_not_a_whole_number_above_0_is_400(self):
        self.fine_ada(5)
        for bad in [0, -5, "5", 2.5, True, None]:
            status, answer = server.dispatch(
                "POST", "/payments", {"member_id": self.member["id"], "amount": bad}
            )
            self.assertEqual(status, 400, bad)
            self.assertEqual(answer, {"error": "amount must be a whole number above 0"})
        self.assertEqual(self.owes_of(self.member["id"]), 125)

    def test_more_than_is_owed_is_400_and_changes_nothing(self):
        fine = self.fine_ada(5)
        status, answer = server.dispatch(
            "POST", "/payments", {"member_id": self.member["id"], "amount": fine + 1}
        )
        self.assertEqual(status, 400)
        self.assertEqual(answer, {"error": "that is more than the member owes"})
        self.assertEqual(self.owes_of(self.member["id"]), fine)


class TestFinesList(FineSetUp):
    def test_no_fines_is_an_empty_list(self):
        status, answer = server.dispatch("GET", "/fines")
        self.assertEqual((status, answer), (200, []))

    def test_the_members_who_owe_most_first_equal_ones_by_id(self):
        _, bo = server.dispatch("POST", "/members", {"name": "Bo"})
        _, cy = server.dispatch("POST", "/members", {"name": "Cy"})
        _, dee = server.dispatch("POST", "/members", {"name": "Dee"})
        _, book3 = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        self.lend(self.book, self.member)   # Ada, 5 days late
        self.lend(self.book2, bo)           # Bo, 10 days late
        self.lend(book3, cy)                # Cy, 5 days late
        self.return_late(self.book, 5)
        self.return_late(self.book2, 10)
        self.return_late(book3, 5)
        status, answer = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        rows = [(r["member_id"], r["name"], r["owes"]) for r in answer]
        self.assertEqual(rows, [
            (bo["id"], "Bo", 250),
            (self.member["id"], "Ada", 125),
            (cy["id"], "Cy", 125),
        ])
        self.assertNotIn(dee["id"], [r["member_id"] for r in answer])


class TestFinesCommand(FineSetUp):
    def test_no_fines_prints_no_fines(self):
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no fines"])

    def test_fines_prints_id_name_and_owes_most_first(self):
        _, bo = server.dispatch("POST", "/members", {"name": "Bo"})
        _, book3 = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        self.lend(self.book, self.member)
        self.lend(book3, bo)
        self.return_late(self.book, 2)   # Ada 50
        self.return_late(book3, 4)       # Bo 100
        code, lines = run_cli("fines")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Bo  100" % bo["id"], "%d  Ada  50" % self.member["id"]])

    def test_members_line_of_a_member_who_owes_ends_with_owes(self):
        self.fine_ada(4)
        _, bo = server.dispatch("POST", "/members", {"name": "Bo"})
        code, lines = run_cli("members")
        self.assertEqual(code, 0)
        ada_line = next(line for line in lines if line.startswith("%d  Ada" % self.member["id"]))
        self.assertTrue(ada_line.endswith(" owes 100"), ada_line)
        bo_line = next(line for line in lines if line.startswith("%d  Bo" % bo["id"]))
        self.assertNotIn(" owes ", bo_line)


class TestPayCommand(FineSetUp):
    def test_pay_prints_what_is_left(self):
        self.fine_ada(4)  # owes 100
        code, lines = run_cli("pay", str(self.member["id"]), "30")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["member %d owes 70" % self.member["id"]])

    def test_pay_more_than_owed_prints_the_message_and_returns_1(self):
        self.fine_ada(4)
        code, lines = run_cli("pay", str(self.member["id"]), "101")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["that is more than the member owes"])
        self.assertEqual(self.owes_of(self.member["id"]), 100)

    def test_pay_bad_amount_prints_the_message_and_returns_1(self):
        self.fine_ada(4)
        for bad in ["0", "abc", "-5", "2.5"]:
            code, lines = run_cli("pay", str(self.member["id"]), bad)
            self.assertEqual(code, 1, bad)
            self.assertEqual(lines, ["amount must be a whole number above 0"])

    def test_pay_no_such_member_returns_1(self):
        code, lines = run_cli("pay", "999", "5")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])

    def test_pay_without_enough_words_prints_usage(self):
        code, lines = run_cli("pay", "1")
        self.assertEqual(code, 2)
        self.assertTrue(lines[0].startswith("usage: pay"))


if __name__ == "__main__":
    unittest.main()
