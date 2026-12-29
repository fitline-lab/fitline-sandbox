import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


def new_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
    return book


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member


def lend(book, member):
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def hold(book, member):
    return server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": member["id"]})


class TestHoldRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_hold_on_a_book_that_is_out_is_created_at_position_one(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, ada)
        status, data = hold(book, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], bob["id"])
        self.assertEqual(data["position"], 1)

    def test_later_holds_get_the_next_positions(self):
        book, ada = new_book(), new_member("Ada")
        lend(book, new_member("Carl"))
        self.assertEqual(hold(book, ada)[1]["position"], 1)
        self.assertEqual(hold(book, new_member("Bob"))[1]["position"], 2)

    def test_a_hold_without_both_ids_is_400(self):
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 1}),
                         (400, {"error": "book_id and member_id are needed"}))
        self.assertEqual(server.dispatch("POST", "/holds", None),
                         (400, {"error": "book_id and member_id are needed"}))

    def test_unknown_book_or_member_is_404(self):
        member = new_member()
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": 99, "member_id": member["id"]}),
                         (404, {"error": "no such book"}))
        book = new_book()
        self.assertEqual(server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": 99}),
                         (404, {"error": "no such member"}))

    def test_a_book_that_is_in_and_unwanted_cannot_be_held(self):
        book, ada = new_book(), new_member()
        self.assertEqual(hold(book, ada), (409, {"error": "the book is available"}))
        self.assertEqual(models.HOLDS, [])

    def test_a_member_who_has_the_book_cannot_hold_it(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "the member has the book"}))

    def test_a_member_cannot_hold_a_book_twice(self):
        book, ada = new_book(), new_member("Ada")
        lend(book, new_member("Carl"))
        hold(book, ada)
        self.assertEqual(hold(book, ada), (409, {"error": "already on hold"}))
        self.assertEqual(len(models.holds_for(book["id"])), 1)

    def test_a_suspended_member_cannot_hold(self):
        book, ada = new_book(), new_member()
        lend(book, new_member("Carl"))
        server.dispatch("POST", "/members/suspend", {"id": ada["id"]})
        self.assertEqual(hold(book, ada), (409, {"error": "the member is suspended"}))

    def test_a_member_has_at_most_max_holds(self):
        ada = new_member()
        books = [new_book("Book %d" % i) for i in range(config.MAX_HOLDS + 1)]
        for book in books:
            lend(book, new_member("Lender %d" % book["id"]))
        for book in books[:config.MAX_HOLDS]:
            self.assertEqual(hold(book, ada)[0], 201)
        self.assertEqual(hold(books[-1], ada), (409, {"error": "the member has too many holds"}))

    def test_the_hold_limit_is_read_when_used(self):
        ada = new_member()
        old = config.MAX_HOLDS
        self.addCleanup(setattr, config, "MAX_HOLDS", old)
        config.MAX_HOLDS = 1
        first, second = new_book("A"), new_book("B")
        lend(first, new_member("Carl"))
        lend(second, new_member("Dana"))
        self.assertEqual(hold(first, ada)[0], 201)
        self.assertEqual(hold(second, ada)[0], 409)

    def test_the_queue_lists_the_holds_oldest_first(self):
        book = new_book()
        lend(book, new_member("Carl"))
        ada, bob = new_member("Ada"), new_member("Bob")
        hold(book, ada)
        hold(book, bob)
        status, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual(status, 200)
        self.assertEqual([(h["member_id"], h["position"]) for h in queue],
                         [(ada["id"], 1), (bob["id"], 2)])
        self.assertEqual(queue[0]["book_id"], book["id"])

    def test_the_queue_of_an_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("GET", "/holds?book_id=99"),
                         (404, {"error": "no such book"}))

    def test_cancel_removes_the_hold_and_the_others_move_up(self):
        book = new_book()
        lend(book, new_member("Carl"))
        ada, bob = new_member("Ada"), new_member("Bob")
        hold(book, ada)
        hold(book, bob)
        status, data = server.dispatch("POST", "/holds/cancel",
                                       {"book_id": book["id"], "member_id": ada["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book["id"])
        self.assertEqual(data["member_id"], ada["id"])
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(bob["id"], 1)])

    def test_cancel_of_a_hold_that_is_not_there_is_404(self):
        book, ada = new_book(), new_member()
        self.assertEqual(server.dispatch("POST", "/holds/cancel",
                                         {"book_id": book["id"], "member_id": ada["id"]}),
                         (404, {"error": "no such hold"}))


class TestHoldsAndLoans(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_returned_book_names_the_next_member(self):
        book, ada, bob = new_book(), new_member("Ada"), new_member("Bob")
        lend(book, new_member("Carl"))
        hold(book, ada)
        hold(book, bob)
        status, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], ada["id"])

    def test_a_returned_book_with_nobody_waiting_names_no_one(self):
        book, ada = new_book(), new_member()
        lend(book, ada)
        _, data = server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertIsNone(data["next_member"])

    def test_while_held_the_book_is_lent_only_to_the_first_in_the_queue(self):
        book = new_book()
        lend(book, new_member("Carl"))
        ada, bob = new_member("Ada"), new_member("Bob")
        hold(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, bob), (409, {"error": "the book is on hold for another member"}))
        self.assertEqual(lend(book, ada)[0], 201)

    def test_the_first_in_the_queue_borrowing_ends_their_hold(self):
        book = new_book()
        lend(book, new_member("Carl"))
        ada, bob = new_member("Ada"), new_member("Bob")
        hold(book, ada)
        hold(book, bob)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        lend(book, ada)
        self.assertIsNone(models.find_hold(book["id"], ada["id"]))
        _, queue = server.dispatch("GET", "/holds?book_id=%d" % book["id"])
        self.assertEqual([(h["member_id"], h["position"]) for h in queue], [(bob["id"], 1)])

    def test_a_book_with_holds_but_nothing_out_can_still_be_lent_to_the_first(self):
        book, ada = new_book(), new_member("Ada")
        lend(book, new_member("Carl"))
        hold(book, ada)
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(lend(book, ada)[0], 201)


class TestHoldCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_holds_lists_the_queue_in_order(self):
        book = new_book()
        lend(book, new_member("Carl"))
        hold(book, new_member("Ada"))
        hold(book, new_member("Bob"))
        code, text = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        lines = text.splitlines()
        self.assertIn("1  member %d" % models.HOLDS[0].member_id, lines)
        self.assertIn("2  member %d" % models.HOLDS[1].member_id, lines)

    def test_holds_of_a_book_with_nobody_waiting(self):
        book = new_book()
        code, text = run_cli("holds", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("no holds", text.splitlines())

    def test_holds_of_an_unknown_book_is_an_error(self):
        code, text = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertIn("no such book", text.splitlines())

    def test_hold_prints_the_position(self):
        book = new_book()
        lend(book, new_member("Carl"))
        ada = new_member("Ada")
        code, text = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 0)
        self.assertIn("hold 1", text.splitlines())

    def test_hold_that_is_refused_prints_the_reason_and_fails(self):
        book, ada = new_book(), new_member("Ada")
        code, text = run_cli("hold", str(book["id"]), str(ada["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is available", text.splitlines())

    def test_hold_with_missing_ids_fails(self):
        code, text = run_cli("hold", "1")
        self.assertEqual(code, 1)
        self.assertIn("book_id and member_id are needed", text.splitlines())

    def test_the_commands_have_help_text(self):
        _, text = run_cli()
        self.assertIn("holds", text)
        self.assertIn("hold", text)
        for name in ("holds", "hold"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
