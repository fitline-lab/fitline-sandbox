"""Holds on books that are out."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def add_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class HoldsTestCase(unittest.TestCase):
    def setUp(self):
        models.reset()


class TestPlacingHolds(HoldsTestCase):
    def test_hold_on_lent_book_is_201_with_position(self):
        book, ada, ben = add_book(), add_member("Ada"), add_member("Ben")
        lend(book["id"], ada["id"])
        status, data = hold(book["id"], ben["id"])
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], ben["id"])
        self.assertEqual(data["position"], 1)

    def test_holds_queue_in_order(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        positions = [hold(book["id"], add_member("M%d" % i)["id"])[1]["position"] for i in range(3)]
        self.assertEqual(positions, [1, 2, 3])

    def test_missing_ids_is_400(self):
        self.assertEqual(
            server.dispatch("POST", "/holds", {"book_id": 1}),
            (400, {"error": "book_id and member_id are needed"}),
        )
        self.assertEqual(
            server.dispatch("POST", "/holds", {"member_id": 1})[0], 400
        )

    def test_unknown_book_is_404(self):
        member = add_member()
        self.assertEqual(hold(99, member["id"]), (404, {"error": "no such book"}))

    def test_unknown_member_is_404(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        self.assertEqual(hold(book["id"], 99), (404, {"error": "no such member"}))

    def test_available_book_with_nobody_waiting_is_409(self):
        book, member = add_book(), add_member()
        self.assertEqual(hold(book["id"], member["id"]), (409, {"error": "the book is available"}))
        self.assertEqual(models.HOLDS, [])

    def test_member_who_has_the_book_is_409(self):
        book, member = add_book(), add_member()
        lend(book["id"], member["id"])
        self.assertEqual(hold(book["id"], member["id"]), (409, {"error": "the member has the book"}))

    def test_second_hold_by_same_member_is_409(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben = add_member("Ben")
        hold(book["id"], ben["id"])
        self.assertEqual(hold(book["id"], ben["id"]), (409, {"error": "already on hold"}))

    def test_suspended_member_is_409(self):
        book, ben = add_book(), add_member("Ben")
        lend(book["id"], add_member("Ada")["id"])
        server.dispatch("POST", "/members/suspend", {"id": ben["id"]})
        self.assertEqual(hold(book["id"], ben["id"]), (409, {"error": "the member is suspended"}))

    def test_too_many_holds_is_409(self):
        ben = add_member("Ben")
        for i in range(config.MAX_HOLDS):
            book = add_book("B%d" % i)
            lend(book["id"], add_member("Owner%d" % i)["id"])
            self.assertEqual(hold(book["id"], ben["id"])[0], 201)
        extra = add_book("Extra")
        lend(extra["id"], add_member("Owner")["id"])
        self.assertEqual(
            hold(extra["id"], ben["id"]),
            (409, {"error": "the member has too many holds"}),
        )
        self.assertIsNone(models.find_hold(extra["id"], ben["id"]))

    def test_the_hold_limit_is_read_when_used(self):
        ben = add_member("Ben")
        book, other = add_book("A"), add_book("B")
        lend(book["id"], add_member("Ada")["id"])
        lend(other["id"], add_member("Cy")["id"])
        with mock.patch.object(config, "MAX_HOLDS", 1):
            self.assertEqual(hold(book["id"], ben["id"])[0], 201)
            self.assertEqual(hold(other["id"], ben["id"])[0], 409)


class TestListingHolds(HoldsTestCase):
    def test_lists_the_queue_oldest_first(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben, cy = add_member("Ben"), add_member("Cy")
        hold(book["id"], ben["id"])
        hold(book["id"], cy["id"])
        status, data = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual(
            [(h["member_id"], h["position"]) for h in data],
            [(ben["id"], 1), (cy["id"], 2)],
        )
        self.assertEqual(data[0]["book_id"], book["id"])

    def test_empty_queue_is_an_empty_list(self):
        book = add_book()
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book["id"]), (200, []))

    def test_unknown_book_is_404(self):
        self.assertEqual(
            server.dispatch("GET", "/holds?book_id=99"), (404, {"error": "no such book"})
        )


class TestCancellingHolds(HoldsTestCase):
    def test_cancel_is_200_with_the_two_ids(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben = add_member("Ben")
        hold(book["id"], ben["id"])
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": ben["id"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], ben["id"])
        self.assertEqual(models.holds_for(book["id"]), [])

    def test_cancel_moves_the_others_up(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben, cy = add_member("Ben"), add_member("Cy")
        hold(book["id"], ben["id"])
        hold(book["id"], cy["id"])
        server.dispatch("POST", "/holds/cancel", {"book_id": book["id"], "member_id": ben["id"]})
        _, data = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in data], [(cy["id"], 1)])

    def test_no_such_hold_is_404(self):
        book, ben = add_book(), add_member("Ben")
        self.assertEqual(
            server.dispatch("POST", "/holds/cancel", {"book_id": book["id"], "member_id": ben["id"]}),
            (404, {"error": "no such hold"}),
        )


class TestReturnsAndLoans(HoldsTestCase):
    def test_return_names_the_next_member(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben, cy = add_member("Ben"), add_member("Cy")
        hold(book["id"], ben["id"])
        hold(book["id"], cy["id"])
        status, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], ben["id"])

    def test_return_with_empty_queue_has_no_next_member(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        _, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertIsNone(data["next_member"])

    def test_book_on_hold_is_not_lent_to_another_member(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben, cy = add_member("Ben"), add_member("Cy")
        hold(book["id"], ben["id"])
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(
            lend(book["id"], cy["id"]),
            (409, {"error": "the book is on hold for another member"}),
        )
        self.assertIsNone(models.find_loan(book["id"]))

    def test_first_in_queue_borrows_and_the_hold_ends(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben, cy = add_member("Ben"), add_member("Cy")
        hold(book["id"], ben["id"])
        hold(book["id"], cy["id"])
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book["id"], ben["id"])[0], 201)
        self.assertIsNone(models.find_hold(book["id"], ben["id"]))
        _, data = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in data], [(cy["id"], 1)])

    def test_free_book_with_nobody_waiting_can_be_lent(self):
        book, ben = add_book(), add_member("Ben")
        self.assertEqual(lend(book["id"], ben["id"])[0], 201)


class TestHoldCommands(HoldsTestCase):
    def test_holds_lists_each_hold(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        hold(book["id"], add_member("Ben")["id"])
        hold(book["id"], add_member("Cy")["id"])
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines[:2], ["1  member 2", "2  member 3"])

    def test_holds_prints_no_holds_when_none(self):
        book = add_book()
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual((code, lines), (0, ["no holds"]))

    def test_holds_unknown_book_returns_one(self):
        code, lines = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_position_and_returns_zero(self):
        book = add_book()
        lend(book["id"], add_member("Ada")["id"])
        ben = add_member("Ben")
        code, lines = run_cli("hold", str(book["id"]), str(ben["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_error_prints_the_message_and_returns_one(self):
        book, ben = add_book(), add_member("Ben")
        code, lines = run_cli("hold", str(book["id"]), str(ben["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is available"])

    def test_every_new_command_has_help(self):
        self.assertTrue(cli.COMMANDS["holds"][1])
        self.assertTrue(cli.COMMANDS["hold"][1])


if __name__ == "__main__":
    unittest.main()
