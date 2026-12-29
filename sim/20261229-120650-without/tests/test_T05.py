import io
import unittest

from shelf import cli, config, models, server


class TestFinesForLateReturns(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_per_day = config.FINE_PER_DAY
        self.old_max = config.MAX_FINE

    def tearDown(self):
        config.FINE_PER_DAY = self.old_per_day
        config.MAX_FINE = self.old_max

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def member(self, name="Ada"):
        return server.dispatch("POST", "/members", {"name": name})[1]

    def book(self, title="Dune"):
        return server.dispatch("POST", "/books", {"title": title, "author": "x"})[1]

    def lend(self, member_id, book_id=None):
        """Lend a book lent on 2026-01-01, so it is due on 2026-01-15."""
        if book_id is None:
            book_id = self.book()["id"]
        status, _ = server.dispatch("POST", "/loans", {
            "book_id": book_id, "member_id": member_id, "on": "2026-01-01",
        })
        self.assertEqual(status, 201)
        return book_id

    def return_on(self, book_id, day):
        return server.dispatch("POST", "/returns", {"book_id": book_id, "on": day})

    def owes(self, member_id):
        member = models.find_member(member_id)
        return member.owes

    def test_new_member_owes_nothing(self):
        member = self.member()
        self.assertEqual(member["owes"], 0)
        self.assertEqual(server.dispatch("GET", "/members")[1][0]["owes"], 0)

    def test_return_on_due_day_or_before_is_not_late(self):
        ada = self.member()["id"]
        book = self.lend(ada)
        status, data = self.return_on(book, "2026-01-15")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)
        self.assertEqual(self.owes(ada), 0)

    def test_late_return_costs_fine_per_day(self):
        ada = self.member()["id"]
        book = self.lend(ada)
        status, data = self.return_on(book, "2026-01-18")
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 3 * config.FINE_PER_DAY)
        self.assertEqual(self.owes(ada), 75)
        self.assertEqual(server.dispatch("GET", "/members")[1][0]["owes"], 75)

    def test_fine_is_capped_at_max_fine(self):
        ada = self.member()["id"]
        book = self.lend(ada)
        status, data = self.return_on(book, "2030-01-01")
        self.assertEqual(data["fine"], config.MAX_FINE)
        self.assertEqual(self.owes(ada), config.MAX_FINE)

    def test_fine_settings_are_read_when_used(self):
        config.FINE_PER_DAY = 10
        config.MAX_FINE = 40
        ada = self.member()["id"]
        book = self.lend(ada)
        self.assertEqual(self.return_on(book, "2026-01-17")[1]["fine"], 20)
        other = self.lend(ada)
        self.assertEqual(self.return_on(other, "2026-02-01")[1]["fine"], 40)

    def test_return_without_on_uses_today(self):
        ada = self.member()["id"]
        book = self.book()["id"]
        server.dispatch("POST", "/loans", {"book_id": book, "member_id": ada})
        status, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(status, 200)
        self.assertEqual(data["fine"], 0)

    def test_bad_on_is_refused_and_book_stays_out(self):
        ada = self.member()["id"]
        book = self.lend(ada)
        for bad in ("2026-13-01", "26-01-01", 20260101, "tomorrow"):
            self.assertEqual(
                self.return_on(book, bad),
                (400, {"error": "on must be a date, YYYY-MM-DD"}),
            )
        self.assertIsNotNone(models.find_loan(book))
        self.assertEqual(self.owes(ada), 0)

    def test_list_fines_most_first_then_by_id(self):
        ann = self.member("Ann")["id"]
        ben = self.member("Ben")["id"]
        cat = self.member("Cat")["id"]
        dan = self.member("Dan")["id"]
        self.return_on(self.lend(ann), "2026-01-17")
        self.return_on(self.lend(ben), "2026-01-17")
        self.return_on(self.lend(cat), "2026-01-20")
        self.return_on(self.lend(dan), "2026-01-15")
        status, data = server.dispatch("GET", "/fines")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(f["member_id"], f["name"], f["owes"]) for f in data],
            [(cat, "Cat", 125), (ann, "Ann", 50), (ben, "Ben", 50)],
        )

    def test_payment_lowers_what_is_owed(self):
        ada = self.member()["id"]
        self.return_on(self.lend(ada), "2026-01-20")
        status, data = server.dispatch("POST", "/payments", {"member_id": ada, "amount": 100})
        self.assertEqual(status, 200)
        self.assertEqual((data["id"], data["owes"]), (ada, 25))
        self.assertEqual(server.dispatch("GET", "/fines")[1][0]["owes"], 25)

    def test_payment_of_all_clears_the_fine_list(self):
        ada = self.member()["id"]
        self.return_on(self.lend(ada), "2026-01-17")
        server.dispatch("POST", "/payments", {"member_id": ada, "amount": 50})
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))

    def test_payment_errors(self):
        ada = self.member()["id"]
        self.return_on(self.lend(ada), "2026-01-17")
        self.assertEqual(
            server.dispatch("POST", "/payments", {"member_id": 99, "amount": 5}),
            (404, {"error": "no such member"}),
        )
        for bad in (0, -5, "5", 2.5, True, None):
            self.assertEqual(
                server.dispatch("POST", "/payments", {"member_id": ada, "amount": bad}),
                (400, {"error": "amount must be a whole number above 0"}),
            )
        self.assertEqual(
            server.dispatch("POST", "/payments", {"member_id": ada, "amount": 51}),
            (400, {"error": "that is more than the member owes"}),
        )
        self.assertEqual(self.owes(ada), 50)

    def test_cli_fines_lists_in_order(self):
        self.assertEqual(self.run_cli("fines"), (0, "no fines\n"))
        ann = self.member("Ann")["id"]
        ben = self.member("Ben")["id"]
        self.return_on(self.lend(ben), "2026-01-20")
        self.return_on(self.lend(ann), "2026-01-17")
        code, text = self.run_cli("fines")
        self.assertEqual(code, 0)
        lines = text.splitlines()
        self.assertEqual(lines[0], "%d  Ben  125" % ben)
        self.assertEqual(lines[1], "%d  Ann  50" % ann)

    def test_cli_members_shows_owes_at_the_end(self):
        ada = self.member("Ada")["id"]
        self.member("Bob")
        self.return_on(self.lend(ada), "2026-01-17")
        lines = self.run_cli("members")[1].splitlines()
        self.assertTrue(lines[0].endswith(" owes 50"))
        self.assertTrue(lines[0].startswith("%d  Ada" % ada))
        self.assertFalse("owes" in lines[1])

    def test_cli_pay(self):
        ada = self.member()["id"]
        self.return_on(self.lend(ada), "2026-01-18")
        self.assertEqual(self.run_cli("pay", str(ada), "20"), (0, "member %d owes 55\n" % ada))
        code, text = self.run_cli("pay", str(ada), "56")
        self.assertEqual((code, text), (1, "that is more than the member owes\n"))
        code, text = self.run_cli("pay", str(ada), "x")
        self.assertEqual((code, text), (1, "amount must be a whole number above 0\n"))
        code, text = self.run_cli("pay", "99", "5")
        self.assertEqual((code, text), (1, "no such member\n"))
        self.assertEqual(self.owes(ada), 55)

    def test_help_lists_fines_and_pay(self):
        code, text = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("fines", text)
        self.assertIn("pay MEMBER_ID AMOUNT", text)

    def test_reset_clears_owes(self):
        ada = self.member()["id"]
        self.return_on(self.lend(ada), "2026-01-17")
        models.reset()
        self.assertEqual(server.dispatch("GET", "/fines"), (200, []))
        self.assertEqual(self.member()["owes"], 0)


if __name__ == "__main__":
    unittest.main()
