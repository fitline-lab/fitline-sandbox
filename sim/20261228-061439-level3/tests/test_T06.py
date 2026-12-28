import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_books(count):
    return [server.dispatch("POST", "/books", {"title": "Book %d" % i, "author": "A"})[1]
            for i in range(count)]


def add_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestHoldSettings(unittest.TestCase):
    def test_the_limit_is_a_setting(self):
        self.assertEqual(config.MAX_HOLDS, 3)


class TestPlacingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_is_201_with_position(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        status, data = hold(book, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_the_queue_is_oldest_first(self):
        ada, bob, cy = add_member("Ada"), add_member("Bob"), add_member("Cy")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        status, data = hold(book, cy)
        self.assertEqual(data["position"], 2)

    def test_missing_ids_are_400(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))
        self.assertEqual(server.dispatch("POST", "/holds", None),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_or_member_is_404(self):
        ada = add_member()
        book = add_books(1)[0]
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 99, "member_id": ada["id"]}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99}),
                         (404, {"error": "no such member"}))

    def test_a_book_that_is_in_with_nobody_waiting_is_available(self):
        ada = add_member()
        book = add_books(1)[0]
        self.assertEqual(hold(book, ada), (409, {"error": "the book is available"}))
        self.assertEqual(models.HOLDS, [])

    def test_a_book_in_with_a_queue_can_be_held(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        cy = add_member("Cy")
        self.assertEqual(hold(book, cy)[0], 201)

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        ada = add_member()
        book = add_books(1)[0]
        lend(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_the_same_book_twice(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        self.assertEqual(hold(book, bob), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        self.assertEqual(hold(book, bob), (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        ada = add_member("Ada")
        books = add_books(config.MAX_HOLDS + 1)
        for book in books:
            lend_to = add_member("Lender %d" % book["id"])
            lend(book, lend_to)
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, ada)[0], 201)
        self.assertEqual(hold(books[-1], ada),
                         (409, {"error": "the member has too many holds"}))

    def test_the_hold_limit_is_read_when_used(self):
        ada = add_member("Ada")
        books = add_books(2)
        for book in books:
            lend(book, add_member("Lender %d" % book["id"]))
        with mock.patch.object(config, "MAX_HOLDS", 1):
            self.assertEqual(hold(books[0], ada)[0], 201)
            self.assertEqual(hold(books[1], ada),
                             (409, {"error": "the member has too many holds"}))


class TestListingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_queue_lists_the_holds_oldest_first(self):
        ada, bob, cy = add_member("Ada"), add_member("Bob"), add_member("Cy")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in data],
                         [(bob["id"], 1), (cy["id"], 2)])
        self.assertEqual(data[0]["book_id"], book["id"])

    def test_an_empty_queue_is_an_empty_list(self):
        book = add_books(1)[0]
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book["id"]), (200, []))

    def test_an_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("GET", "/holds?book_id=abc"),
                         (404, {"error": "no such book"}))


class TestCancellingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_cancelling_a_hold_moves_the_others_up(self):
        ada, bob, cy = add_member("Ada"), add_member("Bob"), add_member("Cy")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book["id"], "member_id": bob["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(cy["id"], 1)])

    def test_no_such_hold_is_404(self):
        ada = add_member()
        book = add_books(1)[0]
        self.assertEqual(server.dispatch("POST", "/holds/cancel",
                                         {"book_id": book["id"], "member_id": ada["id"]}),
                         (404, {"error": "no such hold"}))


class TestHoldsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_only_the_first_in_the_queue_may_borrow(self):
        ada, bob, cy = add_member("Ada"), add_member("Bob"), add_member("Cy")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, cy),
                         (409, {"error": "the book is on hold for another member"}))
        self.assertIsNone(models.find_loan(book["id"]))

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, bob)[0], 201)
        self.assertIsNone(models.find_hold(book["id"], bob["id"]))

    def test_a_book_with_a_queue_still_goes_to_nobody_else(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, ada)[1],
                         {"error": "the book is on hold for another member"})

    def test_a_return_answers_the_next_member(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, bob)
        status, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], bob["id"])

    def test_a_return_with_no_queue_answers_null(self):
        ada = add_member()
        book = add_books(1)[0]
        lend(book, ada)
        _, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertIsNone(data["next_member"])


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue_with_positions(self):
        ada, bob, cy = add_member("Ada"), add_member("Bob"), add_member("Cy")
        book = add_books(1)[0]
        lend(book, ada)
        hold(book, cy)
        hold(book, bob)
        code, out = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % cy["id"], out.splitlines())
        self.assertIn("2  member %d" % bob["id"], out.splitlines())

    def test_holds_says_no_holds_for_an_empty_queue(self):
        add_books(1)
        self.assertEqual(run_cli("holds", "1"), (0, "no holds\n"))

    def test_holds_for_an_unknown_book_returns_1(self):
        code, out = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertIn("no such book", out)

    def test_hold_prints_the_position(self):
        ada, bob = add_member("Ada"), add_member("Bob")
        book = add_books(1)[0]
        lend(book, ada)
        self.assertEqual(run_cli("hold", str(book["id"]), str(bob["id"])),
                         (0, "hold 1\n"))

    def test_hold_prints_the_message_of_a_refusal(self):
        ada = add_member()
        book = add_books(1)[0]
        code, out = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is available", out)

    def test_hold_with_an_unknown_book_returns_1(self):
        ada = add_member()
        code, out = run_cli("hold", "99", str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertIn("no such book", out)

    def test_the_new_commands_have_help(self):
        _, out = run_cli()
        for name in ("holds", "hold"):
            self.assertIn("  %s: " % name, out)


if __name__ == "__main__":
    unittest.main()
