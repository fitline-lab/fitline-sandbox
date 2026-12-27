import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def make_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def make_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def queue_of(book):
    return server.dispatch("GET", "/holds?book_id=%d" % book["id"])[1]


class TestPlaceHold(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_an_out_book_gets_a_position(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        status, data = hold(book, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_positions_follow_the_order_of_the_holds(self):
        book, ada = make_book(), make_member("Ada")
        lend(book, make_member("Lender"))
        bob, cy = make_member("Bob"), make_member("Cy")
        self.assertEqual(hold(book, bob)[1]["position"], 1)
        self.assertEqual(hold(book, cy)[1]["position"], 2)

    def test_a_book_in_the_library_cannot_be_held(self):
        book, ada = make_book(), make_member()
        self.assertEqual(hold(book, ada), (409, {"error": "the book is available"}))

    def test_a_book_with_a_queue_but_no_loan_can_be_held(self):
        book = make_book()
        lend(book, make_member("Lender"))
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        # Nobody has it out now, but a hold is waiting: the queue must be kept.
        models.add_hold(book["id"], make_member("Waiting")["id"])
        self.assertEqual(hold(book, make_member("Late"))[0], 201)

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, ada = make_book(), make_member()
        lend(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_a_book_twice(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        hold(book, bob)
        self.assertEqual(hold(book, bob), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        self.assertEqual(hold(book, bob), (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        ada = make_member("Ada")
        books = [make_book("B%d" % i) for i in range(config.MAX_HOLDS + 1)]
        for book in books:
            lend(book, make_member("Lender %s" % book["title"]))
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, ada)[0], 201)
        self.assertEqual(hold(books[-1], ada), (409, {"error": "the member has too many holds"}))

    def test_the_hold_limit_is_read_when_used(self):
        ada = make_member("Ada")
        first, second = make_book("One"), make_book("Two")
        lend(first, make_member("L1"))
        lend(second, make_member("L2"))
        with mock.patch.object(config, "MAX_HOLDS", 1):
            self.assertEqual(hold(first, ada)[0], 201)
            self.assertEqual(hold(second, ada)[0], 409)

    def test_missing_ids_are_a_bad_request(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "book_id and member_id are needed"})

    def test_unknown_ids_are_not_found(self):
        book, ada = make_book(), make_member()
        lend(book, ada)
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 99, "member_id": 1}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99}),
                         (404, {"error": "no such member"}))


class TestQueue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_queue_lists_the_oldest_first(self):
        book = make_book()
        lend(book, make_member("Lender"))
        bob, cy = make_member("Bob"), make_member("Cy")
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in data],
                         [(bob["id"], 1), (cy["id"], 2)])
        self.assertEqual(data[0]["book_id"], book["id"])

    def test_an_empty_queue_is_an_empty_list(self):
        book = make_book()
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book["id"]), (200, []))

    def test_an_unknown_book_is_not_found(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"), (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("GET", "/holds"), (404, {"error": "no such book"}))

    def test_cancelling_moves_the_others_up(self):
        book = make_book()
        lend(book, make_member("Lender"))
        bob, cy = make_member("Bob"), make_member("Cy")
        hold(book, bob)
        hold(book, cy)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book["id"], "member_id": bob["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue_of(book)],
                         [(cy["id"], 1)])

    def test_cancelling_a_hold_that_is_not_there(self):
        book, ada = make_book(), make_member()
        self.assertEqual(server.dispatch("POST", "/holds/cancel",
                                         {"book_id": book["id"], "member_id": ada["id"]}),
                         (404, {"error": "no such hold"}))

    def test_cancelling_without_ids_is_a_bad_request(self):
        self.assertEqual(server.dispatch("POST", "/holds/cancel", {})[0], 400)


class TestReturnsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_return_names_the_next_member(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        hold(book, bob)
        status, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], bob["id"])
        self.assertEqual(data["book_id"], book["id"])

    def test_a_return_with_nobody_waiting_names_nobody(self):
        book, ada = make_book(), make_member()
        lend(book, ada)
        status, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)
        self.assertIsNone(data["next_member"])

    def test_the_book_is_held_for_the_first_in_the_queue(self):
        book, ada, bob, cy = make_book(), make_member("Ada"), make_member("Bob"), make_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        status, data = lend(book, cy)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the book is on hold for another member"})
        self.assertIsNone(models.find_loan(book["id"]))

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        book, ada, bob, cy = make_book(), make_member("Ada"), make_member("Bob"), make_member("Cy")
        lend(book, ada)
        hold(book, bob)
        hold(book, cy)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, bob)[0], 201)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue_of(book)],
                         [(cy["id"], 1)])

    def test_a_book_on_hold_is_lent_to_anyone_when_nobody_waits(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, bob)[0], 201)


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book = make_book()
        lend(book, make_member("Lender"))
        bob, cy = make_member("Bob"), make_member("Cy")
        hold(book, bob)
        hold(book, cy)
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % bob["id"], lines)
        self.assertIn("2  member %d" % cy["id"], lines)
        self.assertLess(lines.index("1  member %d" % bob["id"]), lines.index("2  member %d" % cy["id"]))

    def test_holds_with_nobody_waiting(self):
        book = make_book()
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("no holds", lines)

    def test_holds_of_an_unknown_book(self):
        code, lines = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertIn("no such book", lines)

    def test_hold_prints_the_position(self):
        book, ada, bob = make_book(), make_member("Ada"), make_member("Bob")
        lend(book, ada)
        code, lines = run_cli("hold", str(book["id"]), str(bob["id"]))
        self.assertEqual(code, 0)
        self.assertIn("hold 1", lines)

    def test_hold_refused_prints_the_message_and_fails(self):
        book, ada = make_book(), make_member("Ada")
        code, lines = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is available", lines)

    def test_hold_with_an_unknown_member(self):
        book, ada = make_book(), make_member("Ada")
        lend(book, ada)
        code, lines = run_cli("hold", str(book["id"]), "99")
        self.assertEqual(code, 1)
        self.assertIn("no such member", lines)

    def test_every_new_command_has_a_help_text(self):
        for name in ("holds", "hold"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
