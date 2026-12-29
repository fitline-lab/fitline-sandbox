import io
import unittest

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "X"})
    return book["id"]


def add_member(name="Ada"):
    _, person = server.dispatch("POST", "/members", {"name": name})
    return person["id"]


def lend(book_id, member_id):
    status, loan = server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
    assert status == 201, loan
    return loan


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestHoldRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_gets_a_position(self):
        book = add_book()
        lend(book, add_member("Ada"))
        status, data = hold(book, add_member("Bo"))
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book)
        self.assertEqual(data["position"], 1)
        status, data = hold(book, add_member("Cy"))
        self.assertEqual(data["position"], 2)

    def test_a_hold_needs_both_ids(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "book_id and member_id are needed")

    def test_unknown_book_or_member_is_404(self):
        member = add_member()
        self.assertEqual(hold(99, member)[1]["error"], "no such book")
        book = add_book()
        self.assertEqual(hold(book, 99)[1]["error"], "no such member")

    def test_a_hold_on_an_available_book_is_refused(self):
        book = add_book()
        status, data = hold(book, add_member())
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the book is available")

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, member = add_book(), add_member()
        lend(book, member)
        status, data = hold(book, member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member has the book")

    def test_a_member_cannot_hold_twice(self):
        book, member = add_book(), add_member()
        lend(book, add_member("Ada"))
        hold(book, member)
        status, data = hold(book, member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "already on hold")

    def test_a_suspended_member_cannot_hold(self):
        book = add_book()
        lend(book, add_member("Ada"))
        member = add_member("Bo")
        server.dispatch("POST", "/members/suspend", {"id": member})
        status, data = hold(book, member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member is suspended")

    def test_a_member_has_at_most_max_holds(self):
        member = add_member("Bo")
        for n in range(config.MAX_HOLDS):
            book = add_book()
            lend(book, add_member("Lender %d" % n))
            self.assertEqual(hold(book, member)[0], 201)
        book = add_book()
        lend(book, add_member("Last lender"))
        status, data = hold(book, member)
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the member has too many holds")

    def test_the_queue_lists_the_oldest_first(self):
        book = add_book()
        lend(book, add_member("Ada"))
        bo, cy = add_member("Bo"), add_member("Cy")
        hold(book, bo)
        hold(book, cy)
        status, queue = server.dispatch("GET", "/holds?book_id=%d" % book)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(q["member_id"], q["position"]) for q in queue],
            [(bo, 1), (cy, 2)],
        )

    def test_the_queue_of_an_unknown_book_is_404(self):
        status, data = server.dispatch("GET", "/holds?book_id=99")
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "no such book")

    def test_cancel_removes_the_hold_and_moves_the_queue(self):
        book = add_book()
        lend(book, add_member("Ada"))
        bo, cy = add_member("Bo"), add_member("Cy")
        hold(book, bo)
        hold(book, cy)
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book, "member_id": bo})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book)
        self.assertEqual(data["member_id"], bo)
        queue = server.dispatch("GET", "/holds?book_id=%d" % book)[1]
        self.assertEqual([q["member_id"] for q in queue], [cy])
        self.assertEqual(queue[0]["position"], 1)

    def test_cancel_without_a_hold_is_404(self):
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": add_book(), "member_id": add_member()})
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "no such hold")

    def test_return_names_the_next_member(self):
        book = add_book()
        lend(book, add_member("Ada"))
        bo = add_member("Bo")
        hold(book, bo)
        status, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], bo)

    def test_return_with_nobody_waiting_names_no_one(self):
        book = add_book()
        lend(book, add_member("Ada"))
        status, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(status, 200)
        self.assertIsNone(data["next_member"])

    def test_a_book_on_hold_is_lent_only_to_the_first(self):
        book = add_book()
        ada, bo, cy = add_member("Ada"), add_member("Bo"), add_member("Cy")
        lend(book, ada)
        hold(book, bo)
        hold(book, cy)
        server.dispatch("POST", "/returns", {"book_id": book})
        status, data = server.dispatch("POST", "/loans", {"book_id": book, "member_id": cy})
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the book is on hold for another member")
        status, _ = server.dispatch("POST", "/loans", {"book_id": book, "member_id": bo})
        self.assertEqual(status, 201)

    def test_borrowing_ends_the_members_hold(self):
        book = add_book()
        ada, bo = add_member("Ada"), add_member("Bo")
        lend(book, ada)
        hold(book, bo)
        server.dispatch("POST", "/returns", {"book_id": book})
        lend(book, bo)
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book)[1], [])


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book = add_book()
        lend(book, add_member("Ada"))
        bo, cy = add_member("Bo"), add_member("Cy")
        hold(book, bo)
        hold(book, cy)
        code, lines = run_cli("holds", str(book))
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "1  member %d" % bo)
        self.assertEqual(lines[1], "2  member %d" % cy)

    def test_holds_says_when_nobody_waits(self):
        book = add_book()
        self.assertEqual(run_cli("holds", str(book)), (0, ["no holds"]))

    def test_holds_of_an_unknown_book_fails(self):
        self.assertEqual(run_cli("holds", "99"), (1, ["no such book"]))

    def test_hold_prints_the_position(self):
        book = add_book()
        lend(book, add_member("Ada"))
        code, lines = run_cli("hold", str(book), str(add_member("Bo")))
        self.assertEqual((code, lines), (0, ["hold 1"]))

    def test_hold_prints_the_refusal_and_fails(self):
        book = add_book()
        code, lines = run_cli("hold", str(book), str(add_member("Bo")))
        self.assertEqual((code, lines), (1, ["the book is available"]))


if __name__ == "__main__":
    unittest.main()
