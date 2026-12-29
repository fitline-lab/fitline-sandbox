import io
import unittest

from shelf import cli, config, models, server


def make_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Someone"})
    return book["id"]


def make_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def queue(book_id):
    status, data = server.dispatch("GET", "/holds?book_id=%d" % book_id)
    assert status == 200, data
    return [(h["member_id"], h["position"]) for h in data]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestHoldsRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_gets_position_one(self):
        book_id, ada, grace = make_book(), make_member("Ada"), make_member("Grace")
        lend(book_id, ada)
        status, data = hold(book_id, grace)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], grace)
        self.assertEqual(data["position"], 1)

    def test_holds_form_a_queue_oldest_first(self):
        book_id = make_book()
        members = [make_member("M%d" % i) for i in range(3)]
        lend(book_id, make_member("Holder"))
        for m in members:
            hold(book_id, m)
        self.assertEqual(queue(book_id), [(members[0], 1), (members[1], 2), (members[2], 3)])

    def test_a_hold_on_a_book_that_is_in_with_nobody_waiting_is_refused(self):
        book_id, ada = make_book(), make_member()
        status, data = hold(book_id, ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the book is available"})

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book_id, ada = make_book(), make_member()
        lend(book_id, ada)
        status, data = hold(book_id, ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has the book"})

    def test_a_member_cannot_hold_twice(self):
        book_id, ada = make_book(), make_member("Ada")
        lend(book_id, make_member("Holder"))
        hold(book_id, ada)
        status, data = hold(book_id, ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "already on hold"})

    def test_a_suspended_member_cannot_hold(self):
        book_id, ada = make_book(), make_member()
        lend(book_id, make_member("Holder"))
        server.dispatch("POST", "/members/suspend", {"id": ada})
        status, data = hold(book_id, ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member is suspended"})

    def test_a_member_cannot_have_more_than_max_holds(self):
        member_id = make_member()
        books = [make_book("B%d" % i) for i in range(config.MAX_HOLDS + 1)]
        for book_id in books:
            lend(book_id, make_member())
        for book_id in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book_id, member_id)[0], 201)
        status, data = hold(books[-1], member_id)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many holds"})
        self.assertIsNone(models.find_hold(books[-1], member_id))

    def test_the_hold_limit_is_read_when_used(self):
        book_id, ada = make_book(), make_member()
        lend(book_id, make_member("Holder"))
        with_limit = config.MAX_HOLDS
        self.addCleanup(setattr, config, "MAX_HOLDS", with_limit)
        config.MAX_HOLDS = 0
        status, data = hold(book_id, ada)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the member has too many holds"})

    def test_hold_needs_both_ids(self):
        status, data = server.dispatch("POST", "/holds", {"book_id": 1})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "book_id and member_id are needed"})

    def test_hold_unknown_book_or_member(self):
        book_id, ada = make_book(), make_member()
        self.assertEqual(hold(999, ada), (404, {"error": "no such book"}))
        self.assertEqual(hold(book_id, 999), (404, {"error": "no such member"}))

    def test_get_holds_for_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=999"),
                         (404, {"error": "no such book"}))

    def test_get_holds_for_book_without_queue_is_empty(self):
        book_id = make_book()
        self.assertEqual(server.dispatch("GET", "/holds?book_id=%d" % book_id), (200, []))

    def test_cancel_removes_the_hold_and_moves_the_queue_up(self):
        book_id = make_book()
        lend(book_id, make_member("Holder"))
        first, second = make_member("First"), make_member("Second")
        hold(book_id, first)
        hold(book_id, second)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book_id, "member_id": first})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], first)
        self.assertEqual(queue(book_id), [(second, 1)])

    def test_cancel_without_a_hold_is_404(self):
        book_id, ada = make_book(), make_member()
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book_id, "member_id": ada})
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "no such hold"})

    def test_return_names_the_next_member(self):
        book_id = make_book()
        holder, first, second = make_member("H"), make_member("A"), make_member("B")
        lend(book_id, holder)
        hold(book_id, first)
        hold(book_id, second)
        status, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], first)

    def test_return_with_nobody_waiting_gives_null(self):
        book_id, ada = make_book(), make_member()
        lend(book_id, ada)
        _, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertIsNone(data["next_member"])

    def test_loan_of_a_held_book_to_another_member_is_refused(self):
        book_id = make_book()
        holder, first, other = make_member("H"), make_member("F"), make_member("O")
        lend(book_id, holder)
        hold(book_id, first)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        status, data = lend(book_id, other)
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "the book is on hold for another member"})
        self.assertIsNone(models.find_loan(book_id))

    def test_the_first_in_queue_borrows_and_the_hold_ends(self):
        book_id = make_book()
        holder, first, second = make_member("H"), make_member("F"), make_member("S")
        lend(book_id, holder)
        hold(book_id, first)
        hold(book_id, second)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        status, _ = lend(book_id, first)
        self.assertEqual(status, 201)
        self.assertIsNone(models.find_hold(book_id, first))
        self.assertEqual(queue(book_id), [(second, 1)])

    def test_loans_to_anyone_are_free_when_nobody_waits(self):
        book_id, ada = make_book(), make_member()
        self.assertEqual(lend(book_id, ada)[0], 201)


class TestHoldsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book_id = make_book()
        lend(book_id, make_member("H"))
        first, second = make_member("F"), make_member("S")
        hold(book_id, first)
        hold(book_id, second)
        code, lines = run_cli("holds", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  member %d" % first, "2  member %d" % second])

    def test_holds_with_no_holds(self):
        book_id = make_book()
        code, lines = run_cli("holds", str(book_id))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no holds"])

    def test_holds_for_unknown_book(self):
        code, lines = run_cli("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_the_position(self):
        book_id = make_book()
        lend(book_id, make_member("H"))
        ada = make_member()
        code, lines = run_cli("hold", str(book_id), str(ada))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_prints_the_refusal_and_returns_1(self):
        book_id, ada = make_book(), make_member()
        code, lines = run_cli("hold", str(book_id), str(ada))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the book is available"])

    def test_both_commands_have_help_text(self):
        for name in ("holds", "hold"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
