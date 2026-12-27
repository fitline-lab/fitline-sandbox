import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    return server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def queue(book):
    return server.dispatch("GET", "/holds?book_id=%d" % book["id"])[1]


def give_back(book):
    return server.dispatch("POST", "/returns", {"book_id": book["id"]})


class TestPlaceHold(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_an_out_book_gets_position_one(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        status, data = hold(book, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_holds_form_a_queue_oldest_first(self):
        book, ada = new_book(), new_member("Ada")
        lend(book, ada)
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book, bob)
        status, data = hold(book, cy)
        self.assertEqual(data["position"], 2)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue(book)],
                         [(bob["id"], 1), (cy["id"], 2)])

    def test_a_hold_on_a_book_nobody_has_is_refused(self):
        book, ada = new_book(), new_member()
        self.assertEqual(hold(book, ada), (409, {"error": "the book is available"}))

    def test_a_hold_on_a_book_that_waits_for_someone_is_allowed(self):
        # The book is in, but somebody is already in the queue.
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        give_back(book)
        status, data = hold(book, new_member("Cy"))
        self.assertEqual(status, 201)
        self.assertEqual(data["position"], 2)

    def test_missing_ids_are_refused(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_or_member(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 99, "member_id": 1}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99}),
                         (404, {"error": "no such member"}))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_the_same_book_twice(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        self.assertEqual(hold(book, bob), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        self.assertEqual(hold(book, bob), (409, {"error": "the member is suspended"}))

    def test_a_member_cannot_have_more_than_max_holds(self):
        ada, bob, cy = new_member("Ada"), new_member("Bob"), new_member("Cy")
        books = [new_book(t) for t in "ABCD"]
        for book in books[:3]:
            lend(book, ada)
        lend(books[3], cy)  # Ada may borrow only MAX_LOANS books
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, bob)[0], 201)
        self.assertEqual(hold(books[-1], bob), (409, {"error": "the member has too many holds"}))
        self.assertEqual(len(models.HOLDS), config.MAX_HOLDS)

    def test_the_holds_limit_is_read_when_used(self):
        ada, bob = new_member("Ada"), new_member("Bob")
        first, second = new_book("A"), new_book("B")
        lend(first, ada)
        lend(second, ada)
        with mock.patch.object(config, "MAX_HOLDS", 1):
            self.assertEqual(hold(first, bob)[0], 201)
            self.assertEqual(hold(second, bob)[0], 409)


class TestQueue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_an_unknown_book_has_no_queue(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"),
                         (404, {"error": "no such book"}))

    def test_an_empty_queue_is_an_empty_list(self):
        book = new_book()
        self.assertEqual(queue(book), [])

    def test_cancel_removes_a_hold_and_moves_the_rest_up(self):
        book, ada = new_book(), new_member("Ada")
        lend(book, ada)
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book["id"], "member_id": bob["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue(book)],
                         [(cy["id"], 1)])

    def test_cancel_without_a_hold_is_404(self):
        book, bob = new_book(), new_member("Bob")
        self.assertEqual(server.dispatch("POST", "/holds/cancel",
                                         {"book_id": book["id"], "member_id": bob["id"]}),
                         (404, {"error": "no such hold"}))

    def test_cancel_missing_ids_is_400(self):
        self.assertEqual(server.dispatch("POST", "/holds/cancel", {"member_id": 1})[0], 400)


class TestReturnsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_return_names_the_next_member(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        hold(book, bob)
        status, data = give_back(book)
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], ada["id"])
        self.assertEqual(data["next_member"], bob["id"])

    def test_a_return_with_nobody_waiting_names_nobody(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        self.assertIsNone(give_back(book)[1]["next_member"])

    def test_the_book_is_held_for_the_first_in_the_queue(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        give_back(book)
        self.assertEqual(lend(book, cy), (409, {"error": "the book is on hold for another member"}))
        self.assertEqual(lend(book, bob)[0], 201)

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        give_back(book)
        self.assertEqual(lend(book, bob)[0], 201)
        self.assertEqual([h["member_id"] for h in queue(book)], [cy["id"]])
        self.assertEqual(queue(book)[0]["position"], 1)

    def test_a_loan_of_a_book_with_no_queue_is_unchanged(self):
        book, ada = new_book(), new_member()
        self.assertEqual(lend(book, ada)[0], 201)


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  member %d" % bob["id"], "2  member %d" % cy["id"]])

    def test_holds_with_nobody_waiting(self):
        book = new_book()
        self.assertEqual(run_cli("holds", str(book["id"])), (0, ["no holds"]))

    def test_holds_of_an_unknown_book(self):
        self.assertEqual(run_cli("holds", "99"), (1, ["no such book"]))

    def test_hold_prints_the_position(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        self.assertEqual(run_cli("hold", str(book["id"]), str(bob["id"])), (0, ["hold 1"]))

    def test_hold_prints_the_refusal_and_returns_1(self):
        book, ada = new_book(), new_member("Ada")
        self.assertEqual(run_cli("hold", str(book["id"]), str(ada["id"])),
                         (1, ["the book is available"]))
        self.assertEqual(run_cli("hold", str(book["id"]), "99"), (1, ["no such member"]))

    def test_hold_without_ids_gives_the_same_message_as_the_route(self):
        self.assertEqual(run_cli("hold", "1"), (1, ["book_id and member_id are needed"]))

    def test_the_commands_are_in_the_help(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        self.assertIn("holds:", text)
        self.assertIn("hold:", text)


if __name__ == "__main__":
    unittest.main()
