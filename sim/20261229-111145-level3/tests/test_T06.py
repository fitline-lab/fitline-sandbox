"""Holds on books that are out."""

import io
import unittest

from shelf import cli, config, models, server


def make_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


def give_back(book):
    return server.dispatch("POST", "/returns", {"book_id": book["id"]})


def suspend(member):
    return server.dispatch("POST", "/members/suspend", {"id": member["id"]})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestPlacingAHold(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = make_book()
        self.ada = make_member("Ada")
        self.bob = make_member("Bob")
        lend(self.book, self.ada)

    def test_a_hold_on_a_book_that_is_out_is_made_with_201(self):
        status, data = hold(self.book, self.bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], self.book["id"])
        self.assertEqual(data["member_id"], self.bob["id"])
        self.assertEqual(data["position"], 1)

    def test_the_second_hold_is_behind_the_first(self):
        carol = make_member("Carol")
        hold(self.book, self.bob)
        status, data = hold(self.book, carol)
        self.assertEqual(status, 201)
        self.assertEqual(data["position"], 2)

    def test_both_ids_are_needed(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": self.book["id"]})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "book_id and member_id are needed"})

    def test_an_unknown_book_is_404(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 999, "member_id": self.bob["id"]})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such book"})

    def test_an_unknown_member_is_404(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": self.book["id"], "member_id": 999})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such member"})

    def test_a_book_that_is_in_and_unwaited_cannot_be_held(self):
        shelf_book = make_book("On the shelf")
        status, data = hold(shelf_book, self.bob)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the book is available"})

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        status, data = hold(self.book, self.ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has the book"})

    def test_a_member_cannot_hold_twice(self):
        hold(self.book, self.bob)
        status, data = hold(self.book, self.bob)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "already on hold"})

    def test_a_suspended_member_cannot_hold(self):
        suspend(self.bob)
        status, data = hold(self.book, self.bob)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})

    def test_a_member_has_at_most_max_holds(self):
        for i in range(config.MAX_HOLDS):
            other = make_book("Other %d" % i)
            lend(other, make_member("Lender %d" % i))
            self.assertEqual(hold(other, self.bob)[0], 201)
        extra = make_book("Extra")
        lend(extra, make_member("Lender extra"))
        status, data = hold(extra, self.bob)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many holds"})

    def test_the_hold_limit_is_read_when_used(self):
        old = config.MAX_HOLDS
        self.addCleanup(setattr, config, "MAX_HOLDS", old)
        config.MAX_HOLDS = 0
        self.assertEqual(hold(self.book, self.bob)[1], {"error": "the member has too many holds"})

    def test_the_max_holds_setting_is_in_config(self):
        self.assertEqual(config.MAX_HOLDS, 3)


class TestTheQueue(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = make_book()
        self.ada = make_member("Ada")
        self.bob = make_member("Bob")
        self.carol = make_member("Carol")
        lend(self.book, self.ada)
        hold(self.book, self.bob)
        hold(self.book, self.carol)

    def test_the_queue_lists_the_holds_oldest_first(self):
        status, data = server.dispatch("GET", "/holds?book_id=%d" % self.book["id"])
        self.assertEqual(status, 200)
        self.assertEqual(
            [(h["member_id"], h["position"]) for h in data],
            [(self.bob["id"], 1), (self.carol["id"], 2)],
        )
        self.assertEqual(data[0]["book_id"], self.book["id"])

    def test_an_unknown_book_has_no_queue(self):
        status, data = server.dispatch("GET", "/holds?book_id=999")
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such book"})

    def test_a_book_without_holds_has_an_empty_queue(self):
        status, data = server.dispatch("GET", "/holds?book_id=%d" % make_book("Free")["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_cancelling_a_hold_takes_it_out_of_the_queue(self):
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": self.book["id"], "member_id": self.bob["id"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book["id"])
        self.assertEqual(data["member_id"], self.bob["id"])
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % self.book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(self.carol["id"], 1)])

    def test_cancelling_a_hold_that_is_not_there_is_404(self):
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": self.book["id"], "member_id": self.ada["id"]}
        )
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such hold"})


class TestReturnsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = make_book()
        self.ada = make_member("Ada")
        self.bob = make_member("Bob")
        self.carol = make_member("Carol")
        lend(self.book, self.ada)
        hold(self.book, self.bob)
        hold(self.book, self.carol)

    def test_a_return_names_the_next_member(self):
        status, data = give_back(self.book)
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], self.bob["id"])

    def test_a_return_with_nobody_waiting_names_nobody(self):
        other = make_book("Nobody waits")
        lend(other, self.ada)
        status, data = give_back(other)
        self.assertEqual(status, 200)
        self.assertIsNone(data["next_member"])

    def test_the_book_is_on_hold_for_the_first_in_the_queue(self):
        give_back(self.book)
        status, data = lend(self.book, self.carol)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the book is on hold for another member"})

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        give_back(self.book)
        status, _ = lend(self.book, self.bob)
        self.assertEqual(status, 201)
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % self.book["id"])
        self.assertEqual([h["member_id"] for h in queue], [self.carol["id"]])
        self.assertEqual(queue[0]["position"], 1)


class TestHoldsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = make_book()
        self.ada = make_member("Ada")
        self.bob = make_member("Bob")
        lend(self.book, self.ada)

    def test_holds_lists_the_queue(self):
        hold(self.book, self.bob)
        code, lines = run_cli("holds", str(self.book["id"]))
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("1  member %d" % self.bob["id"]))

    def test_holds_says_no_holds_for_an_empty_queue(self):
        code, lines = run_cli("holds", str(self.book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no holds"])

    def test_holds_for_an_unknown_book_fails(self):
        code, lines = run_cli("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_the_position(self):
        code, lines = run_cli("hold", str(self.book["id"]), str(self.bob["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_prints_the_refusal_and_fails(self):
        code, lines = run_cli("hold", str(self.book["id"]), str(self.ada["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the member has the book"])

    def test_both_hold_commands_have_help_text(self):
        self.assertTrue(cli.COMMANDS["holds"][1])
        self.assertTrue(cli.COMMANDS["hold"][1])


if __name__ == "__main__":
    unittest.main()
