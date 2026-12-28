import io
import unittest

from shelf import cli, config, models, server


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def give_back(book_id):
    return server.dispatch("POST", "/returns", {"book_id": book_id})


def queue(book_id):
    return server.dispatch("GET", "/holds?book_id=%d" % book_id)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class HoldTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.ada = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.bob = server.dispatch("POST", "/members", {"name": "Bob"})[1]
        self.cy = server.dispatch("POST", "/members", {"name": "Cy"})[1]
        self.book_id = self.book["id"]
        self.ada_id, self.bob_id, self.cy_id = self.ada["id"], self.bob["id"], self.cy["id"]


class TestPlacingHolds(HoldTest):
    def test_a_hold_on_a_book_that_is_available_is_refused(self):
        self.assertEqual(hold(self.book_id, self.ada_id), (409, {"error": "the book is available"}))

    def test_a_hold_on_a_book_that_is_out_takes_the_next_place(self):
        lend(self.book_id, self.ada_id)
        status, data = hold(self.book_id, self.bob_id)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["member_id"], self.bob_id)
        self.assertEqual(data["position"], 1)
        status, data = hold(self.book_id, self.cy_id)
        self.assertEqual(data["position"], 2)

    def test_missing_ids_are_a_bad_request(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": self.book_id})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "book_id and member_id are needed")

    def test_unknown_book_or_member_is_not_found(self):
        lend(self.book_id, self.ada_id)
        self.assertEqual(hold(999, self.bob_id), (404, {"error": "no such book"}))
        self.assertEqual(hold(self.book_id, 999), (404, {"error": "no such member"}))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        lend(self.book_id, self.ada_id)
        self.assertEqual(hold(self.book_id, self.ada_id), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_a_book_twice(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        self.assertEqual(hold(self.book_id, self.bob_id), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        lend(self.book_id, self.ada_id)
        server.dispatch("POST", "/members/suspend", {"id": self.bob_id})
        self.assertEqual(hold(self.book_id, self.bob_id), (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        other_books = [server.dispatch("POST", "/books", {"title": "T%d" % i, "author": "A"})[1]["id"]
                       for i in range(config.MAX_HOLDS + 1)]
        for i, book_id in enumerate(other_books):
            lender = server.dispatch("POST", "/members", {"name": "Lender %d" % i})[1]
            self.assertEqual(lend(book_id, lender["id"])[0], 201)
        for book_id in other_books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book_id, self.bob_id)[0], 201)
        self.assertEqual(hold(other_books[-1], self.bob_id),
                         (409, {"error": "the member has too many holds"}))

    def test_the_limit_is_read_from_config(self):
        lend(self.book_id, self.ada_id)
        old = config.MAX_HOLDS
        try:
            config.MAX_HOLDS = 0
            self.assertEqual(hold(self.book_id, self.bob_id),
                             (409, {"error": "the member has too many holds"}))
        finally:
            config.MAX_HOLDS = old


class TestQueue(HoldTest):
    def test_the_queue_is_oldest_first(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.cy_id)
        hold(self.book_id, self.bob_id)
        status, data = queue(self.book_id)
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in data],
                         [(self.cy_id, 1), (self.bob_id, 2)])
        self.assertEqual(data[0]["book_id"], self.book_id)

    def test_an_unknown_book_is_not_found(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=999"),
                         (404, {"error": "no such book"}))

    def test_cancelling_moves_the_others_up(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        hold(self.book_id, self.cy_id)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": self.book_id, "member_id": self.bob_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["member_id"], self.bob_id)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue(self.book_id)[1]],
                         [(self.cy_id, 1)])

    def test_cancelling_a_hold_that_is_not_there(self):
        self.assertEqual(server.dispatch("POST", "/holds/cancel",
                                         {"book_id": self.book_id, "member_id": self.bob_id}),
                         (404, {"error": "no such hold"}))


class TestReturnsAndLoans(HoldTest):
    def test_a_return_names_the_next_member(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        status, data = give_back(self.book_id)
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], self.bob_id)

    def test_a_return_with_nobody_waiting_names_none(self):
        lend(self.book_id, self.ada_id)
        self.assertIsNone(give_back(self.book_id)[1]["next_member"])

    def test_the_book_is_lent_only_to_the_first_in_the_queue(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        give_back(self.book_id)
        self.assertEqual(lend(self.book_id, self.cy_id),
                         (409, {"error": "the book is on hold for another member"}))
        self.assertEqual(lend(self.book_id, self.bob_id)[0], 201)

    def test_borrowing_ends_the_first_members_hold(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        hold(self.book_id, self.cy_id)
        give_back(self.book_id)
        lend(self.book_id, self.bob_id)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue(self.book_id)[1]],
                         [(self.cy_id, 1)])

    def test_a_book_with_a_queue_can_be_held_when_not_out(self):
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        give_back(self.book_id)
        self.assertEqual(hold(self.book_id, self.cy_id)[1]["position"], 2)


class TestHoldCommands(HoldTest):
    def test_holds_lists_the_queue_or_says_none(self):
        code, lines = run_cli("holds", str(self.book_id))
        self.assertEqual(code, 0)
        self.assertIn("no holds", lines)
        lend(self.book_id, self.ada_id)
        hold(self.book_id, self.bob_id)
        hold(self.book_id, self.cy_id)
        code, lines = run_cli("holds", str(self.book_id))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % self.bob_id, lines)
        self.assertIn("2  member %d" % self.cy_id, lines)

    def test_holds_of_an_unknown_book(self):
        code, lines = run_cli("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_the_position(self):
        lend(self.book_id, self.ada_id)
        code, lines = run_cli("hold", str(self.book_id), str(self.bob_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_prints_the_refusal_and_fails(self):
        code, lines = run_cli("hold", str(self.book_id), str(self.bob_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is available"])

    def test_every_new_command_has_help(self):
        self.assertTrue(cli.COMMANDS["holds"][1])
        self.assertTrue(cli.COMMANDS["hold"][1])


if __name__ == "__main__":
    unittest.main()
