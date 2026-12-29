import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book["id"]


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestPlaceHold(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_is_queued_with_position_one(self):
        book, ada = add_book(), add_member("Ada")
        bob = add_member("Bob")
        lend(book, bob)
        status, data = hold(book, ada)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book)
        self.assertEqual(data["member_id"], ada)
        self.assertEqual(data["position"], 1)

    def test_later_holds_get_later_positions(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        status, data = hold(book, cy)
        self.assertEqual((status, data["position"]), (201, 2))

    def test_a_book_that_is_in_with_nobody_waiting_is_available(self):
        book, ada = add_book(), add_member()
        self.assertEqual(hold(book, ada), (409, {"error": "the book is available"}))

    def test_a_book_that_is_in_but_has_a_queue_can_still_be_held(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        server.dispatch("POST", "/returns", {"book_id": book})
        status, data = hold(book, cy)
        self.assertEqual((status, data["position"]), (201, 2))

    def test_missing_ids_are_refused(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_or_member_is_refused(self):
        book, ada = add_book(), add_member()
        self.assertEqual(hold(99, ada), (404, {"error": "no such book"}))
        self.assertEqual(hold(book, 99), (404, {"error": "no such member"}))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, ada = add_book(), add_member()
        lend(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member has the book"}))

    def test_a_second_hold_by_the_same_member_is_refused(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada = add_member("Ada")
        hold(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada = add_member("Ada")
        models.set_suspended(ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member is suspended"}))

    def test_a_member_may_have_max_holds(self):
        ada = add_member()
        for _ in range(config.MAX_HOLDS):
            book = add_book()
            lend(book, add_member("Bob"))
            self.assertEqual(hold(book, ada)[0], 201)
        book = add_book()
        lend(book, add_member("Cy"))
        self.assertEqual(hold(book, ada), (409, {"error": "the member has too many holds"}))

    def test_the_holds_limit_is_read_from_config(self):
        ada = add_member()
        with mock.patch.object(config, "MAX_HOLDS", 1):
            book = add_book()
            lend(book, add_member("Bob"))
            hold(book, ada)
            other = add_book()
            lend(other, add_member("Cy"))
            status, data = hold(other, ada)
        self.assertEqual((status, data["error"]), (409, "the member has too many holds"))


class TestHoldQueue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_get_holds_lists_the_queue_oldest_first(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        hold(book, cy)
        status, data = server.dispatch("GET", "/holds?book_id=%d" % book)
        self.assertEqual(status, 200)
        queue = [(h["member_id"], h["position"]) for h in data]
        self.assertEqual(queue, [(ada, 1), (cy, 2)])
        self.assertEqual(data[0]["book_id"], book)

    def test_get_holds_of_an_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"),
                         (404, {"error": "no such book"}))

    def test_get_holds_of_a_book_without_holds_is_empty(self):
        book = add_book()
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book), (200, []))

    def test_cancel_removes_the_hold_and_moves_the_others_up(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        hold(book, cy)
        status, data = server.dispatch("POST", "/holds/cancel", {"book_id": book, "member_id": ada})
        self.assertEqual(status, 200)
        self.assertEqual((data["book_id"], data["member_id"]), (book, ada))
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(cy, 1)])

    def test_cancel_with_no_such_hold_is_404(self):
        book, ada = add_book(), add_member()
        self.assertEqual(
            server.dispatch("POST", "/holds/cancel", {"book_id": book, "member_id": ada}),
            (404, {"error": "no such hold"}),
        )


class TestLendingToTheQueue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_while_someone_waits_only_the_first_can_borrow(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        hold(book, cy)
        server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(lend(book, cy), (409, {"error": "the book is on hold for another member"}))
        self.assertIsNone(models.find_loan(book))

    def test_the_first_in_the_queue_can_borrow_and_the_hold_ends(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada = add_member("Ada")
        hold(book, ada)
        server.dispatch("POST", "/returns", {"book_id": book})
        status, _ = lend(book, ada)
        self.assertEqual(status, 201)
        self.assertIsNone(models.find_hold(book, ada))
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book), (200, []))

    def test_a_book_nobody_holds_lends_to_anyone(self):
        book, ada = add_book(), add_member()
        status, _ = lend(book, ada)
        self.assertEqual(status, 201)

    def test_return_names_the_next_member(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        hold(book, cy)
        status, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book)
        self.assertEqual(data["next_member"], ada)

    def test_return_with_nobody_waiting_names_no_one(self):
        book = add_book()
        lend(book, add_member("Bob"))
        _, data = server.dispatch("POST", "/returns", {"book_id": book})
        self.assertIsNone(data["next_member"])


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_prints_the_queue(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada, cy = add_member("Ada"), add_member("Cy")
        hold(book, ada)
        hold(book, cy)
        code, text = run_cli("holds", str(book))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % ada, text.splitlines())
        self.assertIn("2  member %d" % cy, text.splitlines())

    def test_holds_with_no_holds_says_so(self):
        book = add_book()
        self.assertEqual(run_cli("holds", str(book)), (0, "no holds\n"))

    def test_holds_of_an_unknown_book(self):
        self.assertEqual(run_cli("holds", "99"), (1, "no such book\n"))

    def test_hold_prints_the_position(self):
        book = add_book()
        lend(book, add_member("Bob"))
        ada = add_member("Ada")
        self.assertEqual(run_cli("hold", str(book), str(ada)), (0, "hold 1\n"))

    def test_hold_prints_the_refusal_and_returns_1(self):
        book, ada = add_book(), add_member()
        self.assertEqual(run_cli("hold", str(book), str(ada)), (1, "the book is available\n"))

    def test_hold_with_missing_ids_is_refused(self):
        self.assertEqual(run_cli("hold", "1"), (1, "book_id and member_id are needed\n"))

    def test_the_new_commands_are_in_the_help(self):
        code, text = run_cli()
        self.assertEqual(code, 2)
        self.assertIn("holds", text)
        self.assertIn("hold", text)


if __name__ == "__main__":
    unittest.main()
