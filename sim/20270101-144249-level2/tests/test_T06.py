import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def give_back(book):
    return server.dispatch("POST", "/returns", {"book_id": book["id"]})


def queue(book):
    return server.dispatch("GET", "/holds?book_id=%d" % book["id"])


class TestPlacingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = new_book()
        self.ada = new_member("Ada")
        self.bob = new_member("Bob")
        lend(self.book, self.ada)

    def test_a_hold_on_a_book_that_is_out_is_made(self):
        status, data = hold(self.book, self.bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], self.book["id"])
        self.assertEqual(data["member_id"], self.bob["id"])
        self.assertEqual(data["position"], 1)

    def test_holds_form_a_queue_oldest_first(self):
        carol = new_member("Carol")
        self.assertEqual(hold(self.book, self.bob)[1]["position"], 1)
        self.assertEqual(hold(self.book, carol)[1]["position"], 2)

    def test_a_missing_id_is_refused(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_and_member_are_refused(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 99, "member_id": self.bob["id"]})
        self.assertEqual((status, data["error"]), (404, "no such book"))
        status, data = server.dispatch("POST", "/holds", {"book_id": self.book["id"], "member_id": 99})
        self.assertEqual((status, data["error"]), (404, "no such member"))

    def test_a_book_that_is_in_cannot_be_held(self):
        shelf_book = new_book("On the shelf")
        status, data = hold(shelf_book, self.bob)
        self.assertEqual((status, data["error"]), (409, "the book is available"))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        status, data = hold(self.book, self.ada)
        self.assertEqual((status, data["error"]), (409, "the member has the book"))

    def test_a_member_cannot_hold_twice(self):
        hold(self.book, self.bob)
        status, data = hold(self.book, self.bob)
        self.assertEqual((status, data["error"]), (409, "already on hold"))

    def test_a_suspended_member_cannot_hold(self):
        server.dispatch("POST", "/members/suspend", {"id": self.bob["id"]})
        status, data = hold(self.book, self.bob)
        self.assertEqual((status, data["error"]), (409, "the member is suspended"))

    def test_a_member_has_at_most_max_holds(self):
        # Each book is out to its own member, so no one reaches the loan limit.
        books = [new_book() for _ in range(config.MAX_HOLDS + 1)]
        for book in books:
            lend(book, new_member("Lender"))
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, self.bob)[0], 201)
        status, data = hold(books[-1], self.bob)
        self.assertEqual((status, data["error"]), (409, "the member has too many holds"))

    def test_the_limit_is_read_when_used(self):
        with mock.patch.object(config, "MAX_HOLDS", 0):
            status, data = hold(self.book, self.bob)
        self.assertEqual((status, data["error"]), (409, "the member has too many holds"))

    def test_a_refused_hold_is_not_kept(self):
        hold(self.book, self.ada)
        self.assertEqual(len(models.HOLDS), 0)


class TestListingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = new_book()
        lend(self.book, new_member("Ada"))

    def test_the_queue_is_listed_with_positions(self):
        bob, carol = new_member("Bob"), new_member("Carol")
        hold(self.book, bob)
        hold(self.book, carol)
        status, data = queue(self.book)
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in data],
                         [(bob["id"], 1), (carol["id"], 2)])
        self.assertEqual(data[0]["book_id"], self.book["id"])

    def test_an_empty_queue_is_an_empty_list(self):
        self.assertEqual(queue(self.book), (200, []))

    def test_an_unknown_book_is_refused(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"), (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("GET", "/holds?book_id=x"), (404, {"error": "no such book"}))


class TestCancellingHolds(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = new_book()
        self.ada = new_member("Ada")
        self.bob = new_member("Bob")
        self.carol = new_member("Carol")
        lend(self.book, self.ada)
        hold(self.book, self.bob)
        hold(self.book, self.carol)

    def cancel(self, book, member):
        return server.dispatch("POST", "/holds/cancel", {"book_id": book["id"], "member_id": member["id"]})

    def test_a_hold_is_cancelled(self):
        status, data = self.cancel(self.book, self.bob)
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book["id"])
        self.assertEqual(data["member_id"], self.bob["id"])
        queue_now = queue(self.book)[1]
        self.assertEqual([(h["member_id"], h["position"]) for h in queue_now],
                         [(self.carol["id"], 1)])

    def test_a_hold_that_is_not_there_is_refused(self):
        status, data = self.cancel(self.book, self.ada)
        self.assertEqual((status, data["error"]), (404, "no such hold"))

    def test_a_cancelled_hold_can_be_made_again(self):
        self.cancel(self.book, self.bob)
        self.assertEqual(hold(self.book, self.bob)[1]["position"], 2)


class TestHoldsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = new_book()
        self.ada = new_member("Ada")
        self.bob = new_member("Bob")
        self.carol = new_member("Carol")
        lend(self.book, self.ada)
        hold(self.book, self.bob)
        hold(self.book, self.carol)

    def test_a_returned_book_names_the_next_member(self):
        status, data = give_back(self.book)
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], self.bob["id"])

    def test_a_returned_book_with_no_holds_has_no_next_member(self):
        other = new_book()
        lend(other, self.ada)
        self.assertIsNone(give_back(other)[1]["next_member"])

    def test_the_book_is_lent_only_to_the_first_in_the_queue(self):
        give_back(self.book)
        status, data = lend(self.book, self.carol)
        self.assertEqual((status, data["error"]), (409, "the book is on hold for another member"))

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        give_back(self.book)
        self.assertEqual(lend(self.book, self.bob)[0], 201)
        remaining = queue(self.book)[1]
        self.assertEqual([(h["member_id"], h["position"]) for h in remaining],
                         [(self.carol["id"], 1)])

    def test_a_book_with_holds_can_still_be_lent_when_it_is_in_and_no_one_waits(self):
        other = new_book()
        self.assertEqual(lend(other, self.carol)[0], 201)

    def test_the_book_is_held_for_nobody_after_the_queue_is_empty(self):
        server.dispatch("POST", "/holds/cancel", {"book_id": self.book["id"], "member_id": self.bob["id"]})
        server.dispatch("POST", "/holds/cancel", {"book_id": self.book["id"], "member_id": self.carol["id"]})
        give_back(self.book)
        self.assertEqual(lend(self.book, self.carol)[0], 201)


class TestHoldsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = new_book("Dune")
        self.ada = new_member("Ada")
        self.bob = new_member("Bob")
        self.carol = new_member("Carol")
        lend(self.book, self.ada)
        hold(self.book, self.bob)
        hold(self.book, self.carol)

    def test_holds_lists_the_queue(self):
        code, lines = run_cli("holds", str(self.book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  member %d" % self.bob["id"],
                                 "2  member %d" % self.carol["id"]])

    def test_holds_says_when_nobody_waits(self):
        other = new_book("Emma")
        self.assertEqual(run_cli("holds", str(other["id"])), (0, ["no holds"]))

    def test_holds_of_an_unknown_book(self):
        self.assertEqual(run_cli("holds", "99"), (1, ["no such book"]))

    def test_hold_makes_a_hold_and_prints_its_place(self):
        dave = new_member("Dave")
        code, lines = run_cli("hold", str(self.book["id"]), str(dave["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 3"])

    def test_hold_prints_the_refusal(self):
        code, lines = run_cli("hold", str(self.book["id"]), str(self.ada["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the member has the book"])

    def test_hold_of_an_unknown_book(self):
        code, lines = run_cli("hold", "99", str(self.bob["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_the_commands_are_in_the_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("holds:") for line in lines))
        self.assertTrue(any(line.strip().startswith("hold:") for line in lines))


if __name__ == "__main__":
    unittest.main()
