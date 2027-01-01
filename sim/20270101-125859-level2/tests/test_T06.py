"""Holds on books that are out."""

import io
import unittest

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


def cancel(book_id, member_id):
    return server.dispatch("POST", "/holds/cancel", {"book_id": book_id, "member_id": member_id})


def give_back(book_id):
    return server.dispatch("POST", "/returns", {"book_id": book_id})


def queue(book_id):
    return server.dispatch("GET", "/holds?book_id=%d" % book_id)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class HoldsTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = add_book()
        self.ada = add_member("Ada")
        self.ben = add_member("Ben")
        self.cy = add_member("Cy")
        lend(self.book["id"], self.ada["id"])
        self.book_id = self.book["id"]


class TestPostHolds(HoldsTest):
    def test_a_hold_on_a_book_that_is_out_is_queued_and_answers_the_position(self):
        status, data = hold(self.book_id, self.ben["id"])
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["member_id"], self.ben["id"])
        self.assertEqual(data["position"], 1)
        status, data = hold(self.book_id, self.cy["id"])
        self.assertEqual(status, 201)
        self.assertEqual(data["position"], 2)

    def test_missing_ids_are_400(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": self.book_id})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "book_id and member_id are needed")

    def test_unknown_book_or_member_is_404(self):
        status, data = hold(999, self.ben["id"])
        self.assertEqual((status, data["error"]), (404, "no such book"))
        status, data = hold(self.book_id, 999)
        self.assertEqual((status, data["error"]), (404, "no such member"))

    def test_a_book_that_is_in_and_unwanted_is_available(self):
        status, data = hold(add_book("Free")["id"], self.ben["id"])
        self.assertEqual((status, data["error"]), (409, "the book is available"))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        status, data = hold(self.book_id, self.ada["id"])
        self.assertEqual((status, data["error"]), (409, "the member has the book"))

    def test_a_member_cannot_hold_twice(self):
        hold(self.book_id, self.ben["id"])
        status, data = hold(self.book_id, self.ben["id"])
        self.assertEqual((status, data["error"]), (409, "already on hold"))

    def test_a_suspended_member_cannot_hold(self):
        server.dispatch("POST", "/members/suspend", {"id": self.ben["id"]})
        status, data = hold(self.book_id, self.ben["id"])
        self.assertEqual((status, data["error"]), (409, "the member is suspended"))

    def test_a_member_has_at_most_config_max_holds(self):
        books = [add_book("B%d" % i) for i in range(config.MAX_HOLDS + 1)]
        for book in books:
            lender = add_member("Lender %s" % book["title"])
            self.assertEqual(lend(book["id"], lender["id"])[0], 201)
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book["id"], self.ben["id"])[0], 201)
        status, data = hold(books[-1]["id"], self.ben["id"])
        self.assertEqual((status, data["error"]), (409, "the member has too many holds"))

    def test_the_limit_is_read_when_used(self):
        books = [add_book("C%d" % i) for i in range(2)]
        for book in books:
            lend(book["id"], self.cy["id"])
        with_limit = config.MAX_HOLDS
        try:
            config.MAX_HOLDS = 1
            self.assertEqual(hold(books[0]["id"], self.ben["id"])[0], 201)
            status, data = hold(books[1]["id"], self.ben["id"])
            self.assertEqual((status, data["error"]), (409, "the member has too many holds"))
        finally:
            config.MAX_HOLDS = with_limit


class TestGetHolds(HoldsTest):
    def test_the_queue_is_listed_oldest_first_with_positions(self):
        hold(self.book_id, self.ben["id"])
        hold(self.book_id, self.cy["id"])
        status, data = queue(self.book_id)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(h["member_id"], h["position"]) for h in data],
            [(self.ben["id"], 1), (self.cy["id"], 2)],
        )
        self.assertEqual(data[0]["book_id"], self.book_id)

    def test_an_empty_queue_is_an_empty_list(self):
        self.assertEqual(queue(self.book_id), (200, []))

    def test_an_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=999"), (404, {"error": "no such book"}))


class TestCancel(HoldsTest):
    def test_cancel_removes_the_hold_and_moves_the_others_up(self):
        hold(self.book_id, self.ben["id"])
        hold(self.book_id, self.cy["id"])
        status, data = cancel(self.book_id, self.ben["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["member_id"], self.ben["id"])
        _, rest = queue(self.book_id)
        self.assertEqual([(h["member_id"], h["position"]) for h in rest], [(self.cy["id"], 1)])

    def test_no_such_hold_is_404(self):
        status, data = cancel(self.book_id, self.ben["id"])
        self.assertEqual((status, data["error"]), (404, "no such hold"))


class TestLoansOnHold(HoldsTest):
    def test_only_the_first_in_the_queue_can_borrow_the_returned_book(self):
        hold(self.book_id, self.ben["id"])
        hold(self.book_id, self.cy["id"])
        give_back(self.book_id)
        status, data = lend(self.book_id, self.cy["id"])
        self.assertEqual((status, data["error"]), (409, "the book is on hold for another member"))
        status, _ = lend(self.book_id, self.ben["id"])
        self.assertEqual(status, 201)

    def test_borrowing_ends_the_hold(self):
        hold(self.book_id, self.ben["id"])
        give_back(self.book_id)
        lend(self.book_id, self.ben["id"])
        self.assertEqual(queue(self.book_id), (200, []))

    def test_a_book_on_hold_cannot_be_borrowed_by_a_stranger_even_when_in(self):
        hold(self.book_id, self.ben["id"])
        give_back(self.book_id)
        status, data = lend(self.book_id, self.cy["id"])
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the book is on hold for another member")


class TestReturns(HoldsTest):
    def test_the_return_names_the_next_member_or_null(self):
        hold(self.book_id, self.ben["id"])
        hold(self.book_id, self.cy["id"])
        status, data = give_back(self.book_id)
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], self.book_id)
        self.assertEqual(data["member_id"], self.ada["id"])
        self.assertEqual(data["next_member"], self.ben["id"])

    def test_the_return_has_null_when_nobody_waits(self):
        status, data = give_back(self.book_id)
        self.assertEqual(status, 200)
        self.assertIsNone(data["next_member"])


class TestCommandLine(HoldsTest):
    def test_holds_lists_each_hold_with_its_position(self):
        hold(self.book_id, self.ben["id"])
        hold(self.book_id, self.cy["id"])
        code, out = run("holds", str(self.book_id))
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertTrue(lines[0].startswith("1  member %d" % self.ben["id"]))
        self.assertTrue(lines[1].startswith("2  member %d" % self.cy["id"]))

    def test_holds_says_no_holds_when_the_queue_is_empty(self):
        code, out = run("holds", str(self.book_id))
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "no holds")

    def test_holds_of_an_unknown_book_is_an_error(self):
        code, out = run("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "no such book")

    def test_hold_prints_the_position(self):
        code, out = run("hold", str(self.book_id), str(self.ben["id"]))
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("hold 1"))

    def test_hold_prints_the_message_of_a_refusal_and_returns_1(self):
        code, out = run("hold", str(self.book_id), str(self.ada["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(out.strip(), "the member has the book")

    def test_each_command_has_help_text(self):
        for name in ("holds", "hold"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
