"""Holds on books that are out."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


def new_book(title="Book"):
    return server.dispatch("POST", "/books", {"title": title, "author": "A"})[1]


def new_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def queue(book):
    return server.dispatch("GET", "/holds?book_id=%d" % book["id"])


def give_back(book):
    return server.dispatch("POST", "/returns", {"book_id": book["id"]})


class HoldTestCase(unittest.TestCase):
    def setUp(self):
        models.reset()


class TestPlacingHolds(HoldTestCase):
    def test_a_member_can_wait_for_a_book_that_is_out(self):
        book, owner, waiter = new_book(), new_member("Owner"), new_member("Waiter")
        lend(book, owner)
        status, data = hold(book, waiter)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], waiter["id"])
        self.assertEqual(data["position"], 1)

    def test_positions_follow_the_order_of_asking(self):
        book = new_book()
        lend(book, new_member("Owner"))
        first, second = new_member("First"), new_member("Second")
        hold(book, first)
        self.assertEqual(hold(book, second)[1]["position"], 2)

    def test_a_book_that_is_in_with_nobody_waiting_is_available(self):
        status, data = hold(new_book(), new_member())
        self.assertEqual((status, data), (409, {"error": "the book is available"}))

    def test_a_book_in_with_someone_waiting_can_be_held(self):
        book = new_book()
        lend(book, new_member("Owner"))
        hold(book, new_member("First"))
        self.assertEqual(hold(book, new_member("Second"))[0], 201)

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, member = new_book(), new_member()
        lend(book, member)
        self.assertEqual(hold(book, member), (409, {"error": "the member has the book"}))

    def test_a_second_hold_by_the_same_member_is_refused(self):
        book = new_book()
        lend(book, new_member("Owner"))
        waiter = new_member("Waiter")
        hold(book, waiter)
        self.assertEqual(hold(book, waiter), (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book = new_book()
        lend(book, new_member("Owner"))
        waiter = new_member("Waiter")
        models.set_suspended(waiter["id"], True)
        self.assertEqual(hold(book, waiter), (409, {"error": "the member is suspended"}))

    def test_a_member_cannot_hold_more_than_max_holds(self):
        member = new_member("Waiter")
        for i in range(config.MAX_HOLDS):
            book = new_book("B%d" % i)
            lend(book, new_member("Owner%d" % i))
            self.assertEqual(hold(book, member)[0], 201)
        extra = new_book("Extra")
        lend(extra, new_member("Owner"))
        self.assertEqual(hold(extra, member), (409, {"error": "the member has too many holds"}))

    def test_the_hold_limit_is_read_when_used(self):
        member = new_member("Waiter")
        book = new_book("One")
        lend(book, new_member("Owner"))
        with mock.patch.object(config, "MAX_HOLDS", 0):
            self.assertEqual(hold(book, member)[1]["error"], "the member has too many holds")

    def test_missing_ids_are_400(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual((status, data), (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_and_member_are_404(self):
        book, member = new_book(), new_member()
        self.assertEqual(
            server.dispatch("POST", "/holds", {"book_id": 99, "member_id": member["id"]}),
            (404, {"error": "no such book"}),
        )
        self.assertEqual(
            server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99}),
            (404, {"error": "no such member"}),
        )


class TestListingHolds(HoldTestCase):
    def test_the_queue_is_listed_oldest_first(self):
        book = new_book()
        lend(book, new_member("Owner"))
        first, second = new_member("First"), new_member("Second")
        hold(book, first)
        hold(book, second)
        status, data = queue(book)
        self.assertEqual(status, 200)
        self.assertEqual([h["member_id"] for h in data], [first["id"], second["id"]])
        self.assertEqual([h["position"] for h in data], [1, 2])
        self.assertEqual(data[0]["book_id"], book["id"])

    def test_an_empty_queue_is_an_empty_list(self):
        book = new_book()
        self.assertEqual(queue(book), (200, []))

    def test_an_unknown_book_is_404(self):
        self.assertEqual(
            server.dispatch("GET", "/holds?book_id=99"),
            (404, {"error": "no such book"}),
        )


class TestCancelling(HoldTestCase):
    def test_cancelling_a_hold_moves_the_others_up(self):
        book = new_book()
        lend(book, new_member("Owner"))
        first, second = new_member("First"), new_member("Second")
        hold(book, first)
        hold(book, second)
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": first["id"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], first["id"])
        remaining = queue(book)[1]
        self.assertEqual([(h["member_id"], h["position"]) for h in remaining], [(second["id"], 1)])

    def test_cancelling_a_hold_that_is_not_there_is_404(self):
        book, member = new_book(), new_member()
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": member["id"]}
        )
        self.assertEqual((status, data), (404, {"error": "no such hold"}))


class TestLendingAHeldBook(HoldTestCase):
    def setUp(self):
        super().setUp()
        self.book = new_book()
        self.owner = new_member("Owner")
        self.first = new_member("First")
        self.second = new_member("Second")
        lend(self.book, self.owner)
        hold(self.book, self.first)
        hold(self.book, self.second)

    def test_the_return_names_the_next_member(self):
        status, data = give_back(self.book)
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], self.first["id"])
        self.assertEqual(data["book_id"], self.book["id"])

    def test_the_return_names_nobody_when_the_queue_is_empty(self):
        book = new_book("Alone")
        lend(book, new_member("Owner"))
        self.assertIsNone(give_back(book)[1]["next_member"])

    def test_another_member_cannot_borrow_while_somebody_waits(self):
        give_back(self.book)
        self.assertEqual(
            lend(self.book, self.second),
            (409, {"error": "the book is on hold for another member"}),
        )

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        give_back(self.book)
        self.assertEqual(lend(self.book, self.first)[0], 201)
        remaining = queue(self.book)[1]
        self.assertEqual([h["member_id"] for h in remaining], [self.second["id"]])

    def test_the_book_is_out_is_still_the_message_while_it_is_out(self):
        self.assertEqual(
            lend(self.book, self.first),
            (409, {"error": "the book is out"}),
        )


class TestCommandLine(HoldTestCase):
    def test_holds_lists_the_queue(self):
        book = new_book("Dune")
        lend(book, new_member("Owner"))
        hold(book, new_member("Ada"))
        hold(book, new_member("Bob"))
        code, text = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        lines = text.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("1  member 2"))
        self.assertTrue(lines[1].startswith("2  member 3"))

    def test_holds_with_nobody_waiting_says_no_holds(self):
        book = new_book()
        code, text = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("no holds", text)

    def test_holds_of_an_unknown_book_fails(self):
        code, text = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertIn("no such book", text)

    def test_hold_prints_the_position(self):
        book = new_book()
        lend(book, new_member("Owner"))
        member = new_member("Waiter")
        code, text = run_cli("hold", str(book["id"]), str(member["id"]))
        self.assertEqual(code, 0)
        self.assertIn("hold 1", text)

    def test_hold_prints_the_refusal_and_fails(self):
        book = new_book()
        code, text = run_cli("hold", str(book["id"]), "99")
        self.assertEqual(code, 1)
        self.assertIn("no such member", text)

    def test_the_commands_have_help_text(self):
        code, text = run_cli()
        self.assertEqual(code, 2)
        self.assertIn("holds", text)
        self.assertIn("hold", text)


if __name__ == "__main__":
    unittest.main()
