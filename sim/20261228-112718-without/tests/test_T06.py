import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    _, data = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return data["id"]


def new_member(name="Ada"):
    _, data = server.dispatch("POST", "/members", {"name": name})
    return data["id"]


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def queue(book_id):
    status, data = server.dispatch("GET", "/holds?book_id=%d" % book_id)
    assert status == 200, data
    return [(h["member_id"], h["position"]) for h in data]


class TestPlaceHold(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_hold_on_a_book_that_is_out_is_created_with_position_one(self):
        book_id, owner, waiter = new_book(), new_member("Owner"), new_member("Waiter")
        lend(book_id, owner)
        status, data = hold(book_id, waiter)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], waiter)
        self.assertEqual(data["position"], 1)

    def test_positions_follow_arrival_order(self):
        book_id, owner = new_book(), new_member("Owner")
        lend(book_id, owner)
        first, second = new_member("First"), new_member("Second")
        self.assertEqual(hold(book_id, first)[1]["position"], 1)
        self.assertEqual(hold(book_id, second)[1]["position"], 2)

    def test_missing_ids_are_a_400(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "book_id and member_id are needed")

    def test_unknown_book_and_member_are_404(self):
        member_id = new_member()
        self.assertEqual(hold(999, member_id), (404, {"error": "no such book"}))
        book_id = new_book()
        self.assertEqual(hold(book_id, 999), (404, {"error": "no such member"}))

    def test_book_that_is_in_and_unwaited_is_available(self):
        status, data = hold(new_book(), new_member())
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "the book is available")

    def test_member_who_has_the_book_cannot_hold_it(self):
        book_id, member_id = new_book(), new_member()
        lend(book_id, member_id)
        self.assertEqual(hold(book_id, member_id), (409, {"error": "the member has the book"}))

    def test_second_hold_by_same_member_is_refused(self):
        book_id, owner, waiter = new_book(), new_member("Owner"), new_member("Waiter")
        lend(book_id, owner)
        hold(book_id, waiter)
        self.assertEqual(hold(book_id, waiter), (409, {"error": "already on hold"}))

    def test_suspended_member_cannot_hold(self):
        book_id, owner, waiter = new_book(), new_member("Owner"), new_member("Waiter")
        lend(book_id, owner)
        server.dispatch("POST", "/members/suspend", {"id": waiter})
        self.assertEqual(hold(book_id, waiter), (409, {"error": "the member is suspended"}))

    def test_member_with_max_holds_is_refused(self):
        waiter = new_member("Waiter")
        books = [new_book("Book %d" % i) for i in range(config.MAX_HOLDS + 1)]
        for i, book_id in enumerate(books):
            lend(book_id, new_member("Owner %d" % i))
        for book_id in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book_id, waiter)[0], 201)
        self.assertEqual(
            hold(books[-1], waiter),
            (409, {"error": "the member has too many holds"}),
        )

    def test_max_holds_is_read_when_used(self):
        owner, waiter = new_member("Owner"), new_member("Waiter")
        book_id, other = new_book(), new_book()
        lend(book_id, owner)
        lend(other, owner)
        with mock.patch.object(config, "MAX_HOLDS", 1):
            self.assertEqual(hold(book_id, waiter)[0], 201)
            self.assertEqual(hold(other, waiter)[0], 409)


class TestQueue(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_get_holds_lists_queue_oldest_first(self):
        book_id, owner = new_book(), new_member("Owner")
        lend(book_id, owner)
        a, b = new_member("A"), new_member("B")
        hold(book_id, a)
        hold(book_id, b)
        status, data = server.dispatch("GET", "/holds?book_id=%d" % book_id)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(h["book_id"], h["member_id"], h["position"]) for h in data],
            [(book_id, a, 1), (book_id, b, 2)],
        )

    def test_get_holds_for_unknown_book_is_404(self):
        self.assertEqual(
            server.dispatch("GET", "/holds?book_id=999"),
            (404, {"error": "no such book"}),
        )

    def test_cancel_removes_hold_and_moves_up_the_queue(self):
        book_id, owner = new_book(), new_member("Owner")
        lend(book_id, owner)
        a, b = new_member("A"), new_member("B")
        hold(book_id, a)
        hold(book_id, b)
        status, data = server.dispatch("POST", "/holds/cancel", {"book_id": book_id, "member_id": a})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], a)
        self.assertEqual(queue(book_id), [(b, 1)])

    def test_cancel_without_a_hold_is_404(self):
        status, data = server.dispatch("POST", "/holds/cancel", {"book_id": 1, "member_id": 1})
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "no such hold")


class TestLendingWithHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_return_names_the_next_member(self):
        book_id, owner, a, b = new_book(), new_member("Owner"), new_member("A"), new_member("B")
        lend(book_id, owner)
        hold(book_id, a)
        hold(book_id, b)
        status, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["next_member"], a)

    def test_return_with_empty_queue_names_nobody(self):
        book_id, owner = new_book(), new_member("Owner")
        lend(book_id, owner)
        _, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertIsNone(data["next_member"])

    def test_book_on_hold_is_lent_only_to_first_in_queue(self):
        book_id, owner, a, b = new_book(), new_member("Owner"), new_member("A"), new_member("B")
        lend(book_id, owner)
        hold(book_id, a)
        hold(book_id, b)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(
            lend(book_id, b),
            (409, {"error": "the book is on hold for another member"}),
        )
        self.assertEqual(lend(book_id, a)[0], 201)

    def test_borrowing_ends_the_hold(self):
        book_id, owner, a, b = new_book(), new_member("Owner"), new_member("A"), new_member("B")
        lend(book_id, owner)
        hold(book_id, a)
        hold(book_id, b)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        lend(book_id, a)
        self.assertEqual(queue(book_id), [(b, 1)])
        self.assertEqual(
            server.dispatch("POST", "/holds/cancel", {"book_id": book_id, "member_id": a})[0],
            404,
        )

    def test_book_with_a_queue_but_not_lent_is_not_available(self):
        book_id, owner, a = new_book(), new_member("Owner"), new_member("A")
        lend(book_id, owner)
        hold(book_id, a)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        status, data = hold(book_id, new_member("B"))
        self.assertEqual(status, 201)
        self.assertEqual(data["position"], 2)

    def test_lending_without_holds_is_unchanged(self):
        book_id, member_id = new_book(), new_member()
        self.assertEqual(lend(book_id, member_id)[0], 201)


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_queue_lines(self):
        book_id, owner, a, b = new_book(), new_member("Owner"), new_member("A"), new_member("B")
        lend(book_id, owner)
        hold(book_id, a)
        hold(book_id, b)
        code, lines = run_cli("holds", str(book_id))
        self.assertEqual(code, 0)
        self.assertIn("1  member %d" % a, lines)
        self.assertIn("2  member %d" % b, lines)

    def test_holds_with_no_queue_says_so(self):
        code, lines = run_cli("holds", str(new_book()))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no holds"])

    def test_holds_for_unknown_book_fails(self):
        code, lines = run_cli("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_position(self):
        book_id, owner, a = new_book(), new_member("Owner"), new_member("A")
        lend(book_id, owner)
        code, lines = run_cli("hold", str(book_id), str(a))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_prints_the_refusal_and_fails(self):
        book_id, member_id = new_book(), new_member()
        code, lines = run_cli("hold", str(book_id), str(member_id))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is available"])

    def test_hold_with_missing_arguments_fails(self):
        code, lines = run_cli("hold", "1")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["book_id and member_id are needed"])

    def test_new_commands_have_help_text(self):
        for name in ("holds", "hold"):
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
