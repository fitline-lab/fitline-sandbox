import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def give_back(book_id):
    return server.dispatch("POST", "/returns", {"book_id": book_id})


class TestHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_max_holds_is_set_in_config(self):
        self.assertEqual(config.MAX_HOLDS, 3)

    def test_a_hold_on_a_book_that_is_out_is_queued(self):
        book = new_book()
        ada, bob = new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        status, data = hold(book["id"], bob["id"])
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_holds_form_a_queue_oldest_first(self):
        book = new_book()
        ada, bob, cy = new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        status, data = hold(book["id"], cy["id"])
        self.assertEqual(data["position"], 2)
        status, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue],
                         [(bob["id"], 1), (cy["id"], 2)])

    def test_missing_ids_are_400(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_or_member_is_404(self):
        book = new_book()
        member = new_member()
        self.assertEqual(hold(999, member["id"]), (404, {"error": "no such book"}))
        self.assertEqual(hold(book["id"], 999), (404, {"error": "no such member"}))

    def test_a_book_that_is_in_and_unwaited_is_available(self):
        book, member = new_book(), new_member()
        self.assertEqual(hold(book["id"], member["id"]),
                         (409, {"error": "the book is available"}))

    def test_the_member_who_has_the_book_cannot_hold_it(self):
        book, member = new_book(), new_member()
        lend(book["id"], member["id"])
        self.assertEqual(hold(book["id"], member["id"]),
                         (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_twice(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        self.assertEqual(hold(book["id"], bob["id"]),
                         (409, {"error": "already on hold"}))

    def test_a_suspended_member_cannot_hold(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        server.dispatch("POST", "/members/suspend", {"id": bob["id"]})
        self.assertEqual(hold(book["id"], bob["id"]),
                         (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        bob = new_member("Bob")
        books = [new_book("Book %d" % i) for i in range(config.MAX_HOLDS + 1)]
        for i, book in enumerate(books):
            lender = new_member("Lender %d" % i)
            self.assertEqual(lend(book["id"], lender["id"])[0], 201)
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book["id"], bob["id"])[0], 201)
        self.assertEqual(hold(books[-1]["id"], bob["id"]),
                         (409, {"error": "the member has too many holds"}))

    def test_cancel_removes_the_hold_and_moves_the_queue(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        hold(book["id"], cy["id"])
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book["id"], "member_id": bob["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue],
                         [(cy["id"], 1)])

    def test_cancel_without_a_hold_is_404(self):
        book, member = new_book(), new_member()
        self.assertEqual(
            server.dispatch("POST", "/holds/cancel", {"book_id": book["id"], "member_id": member["id"]}),
            (404, {"error": "no such hold"}))

    def test_list_for_an_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=999"),
                         (404, {"error": "no such book"}))


class TestHoldQueueAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_return_names_the_next_member(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        status, data = give_back(book["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], bob["id"])

    def test_return_with_nobody_waiting_names_no_one(self):
        book, ada = new_book(), new_member()
        lend(book["id"], ada["id"])
        status, data = give_back(book["id"])
        self.assertEqual(status, 200)
        self.assertIsNone(data["next_member"])

    def test_only_the_first_in_the_queue_may_borrow(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        hold(book["id"], cy["id"])
        give_back(book["id"])
        self.assertEqual(lend(book["id"], cy["id"]),
                         (409, {"error": "the book is on hold for another member"}))

    def test_the_first_in_the_queue_borrows_and_the_hold_ends(self):
        book, ada, bob, cy = new_book(), new_member("Ada"), new_member("Bob"), new_member("Cy")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        hold(book["id"], cy["id"])
        give_back(book["id"])
        self.assertEqual(lend(book["id"], bob["id"])[0], 201)
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue],
                         [(cy["id"], 1)])


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        hold(book["id"], bob["id"])
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  member %d" % bob["id"]])

    def test_holds_with_nobody_waiting(self):
        book = new_book()
        code, lines = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no holds"])

    def test_holds_for_an_unknown_book_returns_1(self):
        code, lines = run_cli("holds", "999")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_hold_prints_the_position(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book["id"], ada["id"])
        code, lines = run_cli("hold", str(book["id"]), str(bob["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["hold 1"])

    def test_hold_that_is_refused_prints_the_message_and_returns_1(self):
        book, ada = new_book(), new_member("Ada")
        lend(book["id"], ada["id"])
        code, lines = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["the member has the book"])

    def test_every_command_has_help(self):
        for name in ("holds", "hold"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
