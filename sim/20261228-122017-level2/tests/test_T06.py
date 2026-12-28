import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


class TestHoldRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_gets_a_position(self):
        book = new_book()
        ada, bob = new_member("Ada"), new_member("Bob")
        lend(book, ada)
        status, data = hold(book, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_the_queue_is_oldest_first(self):
        book = new_book()
        ada, bob, cy = new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        status, data = hold(book, cy)
        self.assertEqual(data["position"], 2)
        status, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue],
                         [(bob["id"], 1), (cy["id"], 2)])
        self.assertEqual(queue[0]["book_id"], book["id"])

    def test_a_hold_needs_both_ids(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "book_id and member_id are needed"})

    def test_unknown_book_or_member(self):
        book, ada = new_book(), new_member()
        status, data = server.dispatch("POST", "/holds", {"book_id": 99, "member_id": ada["id"]})
        self.assertEqual((status, data), (404, {"error": "no such book"}))
        status, data = server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99})
        self.assertEqual((status, data), (404, {"error": "no such member"}))

    def test_a_book_that_is_in_with_nobody_waiting_is_available(self):
        book, ada = new_book(), new_member()
        status, data = hold(book, ada)
        self.assertEqual((status, data), (409, {"error": "the book is available"}))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        status, data = hold(book, ada)
        self.assertEqual((status, data), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_twice(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        status, data = hold(book, bob)
        self.assertEqual((status, data), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        server.dispatch("POST", "/members/suspend", {"id": bob["id"], "suspended": True})
        status, data = hold(book, bob)
        self.assertEqual((status, data), (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        ada = new_member("Ada")
        bob = new_member("Bob")
        books = [new_book("Book %d" % i) for i in range(config.MAX_HOLDS + 1)]
        for book in books:
            models.lend(book["id"], bob["id"])  # set up the loans directly: bob may have only MAX_LOANS
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, ada)[0], 201)
        status, data = hold(books[-1], ada)
        self.assertEqual((status, data), (409, {"error": "the member has too many holds"}))

    def test_the_hold_limit_is_read_when_used(self):
        old = config.MAX_HOLDS
        self.addCleanup(setattr, config, "MAX_HOLDS", old)
        config.MAX_HOLDS = 1
        ada, bob = new_member("Ada"), new_member("Bob")
        first, second = new_book("A"), new_book("B")
        lend(first, bob)
        lend(second, bob)
        self.assertEqual(hold(first, ada)[0], 201)
        status, _ = hold(second, ada)
        self.assertEqual(status, 409)

    def test_cancel_removes_the_hold(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": bob["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(cy["id"], 1)])

    def test_cancel_without_a_hold(self):
        book, ada = new_book(), new_member()
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": ada["id"]})
        self.assertEqual((status, data), (404, {"error": "no such hold"}))

    def test_holds_of_an_unknown_book(self):
        status, data = server.dispatch("GET", "/holds?book_id=99")
        self.assertEqual((status, data), (404, {"error": "no such book"}))

    def test_return_names_the_next_member(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        _, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertIsNone(data["next_member"])
        lend(book, ada)
        hold(book, bob)
        _, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(data["next_member"], bob["id"])

    def test_the_book_stays_on_hold_for_the_first_in_queue(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        status, data = lend(book, cy)
        self.assertEqual((status, data), (409, {"error": "the book is on hold for another member"}))
        status, _ = lend(book, bob)
        self.assertEqual(status, 201)

    def test_borrowing_ends_the_hold(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        lend(book, bob)
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(queue, [])
        self.assertIsNone(models.find_hold(book["id"], bob["id"]))

    def test_the_returned_book_is_kept_for_the_queue_even_for_the_lender(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, ada)[0], 409)


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % bob["id"], lines)

    def test_holds_says_when_there_are_none(self):
        book = new_book()
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no holds"])

    def test_holds_of_an_unknown_book(self):
        code, lines = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_the_position(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        code, lines = run_cli("hold", str(book["id"]), str(bob["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_prints_the_error_of_the_route(self):
        book, ada = new_book(), new_member()
        code, lines = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is available"])

    def test_hold_with_an_unknown_member(self):
        book = new_book()
        code, lines = run_cli("hold", str(book["id"]), "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such member"])


if __name__ == "__main__":
    unittest.main()
