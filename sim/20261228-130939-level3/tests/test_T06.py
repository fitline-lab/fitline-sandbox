import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def new_book(title="Book"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "A"})
    return book["id"]


def new_member(name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    return member["id"]


def lend(book_id, member_id):
    return server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})


def hold(book_id, member_id):
    return server.dispatch("POST", "/holds", {"book_id": book_id, "member_id": member_id})


def queue(book_id):
    return server.dispatch("GET", "/holds?book_id=%d" % book_id)


class TestHolds(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_settings_has_max_holds(self):
        self.assertEqual(config.MAX_HOLDS, 3)

    def test_hold_on_a_lent_book_is_created_at_position_1(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob = new_member("Bob")
        status, data = hold(book_id, bob)
        self.assertEqual(status, 201)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], bob)
        self.assertEqual(data["position"], 1)

    def test_hold_positions_follow_the_order_of_asking(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        status, data = hold(book_id, cy)
        self.assertEqual(status, 201)
        self.assertEqual(data["position"], 2)

    def test_hold_needs_both_ids(self):
        self.assertEqual(
            server.dispatch("POST", "/holds", {"book_id": 1}),
            (400, {"error": "book_id and member_id are needed"}),
        )

    def test_hold_unknown_book_is_404(self):
        member_id = new_member()
        self.assertEqual(hold(99, member_id), (404, {"error": "no such book"}))

    def test_hold_unknown_member_is_404(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        self.assertEqual(hold(book_id, 99), (404, {"error": "no such member"}))

    def test_hold_on_a_book_that_is_available_is_refused(self):
        book_id = new_book()
        self.assertEqual(
            hold(book_id, new_member()),
            (409, {"error": "the book is available"}),
        )

    def test_member_who_has_the_book_cannot_hold_it(self):
        book_id = new_book()
        ada = new_member("Ada")
        lend(book_id, ada)
        self.assertEqual(hold(book_id, ada), (409, {"error": "the member has the book"}))

    def test_second_hold_by_same_member_is_refused(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob = new_member("Bob")
        hold(book_id, bob)
        self.assertEqual(hold(book_id, bob), (409, {"error": "already on hold"}))

    def test_suspended_member_cannot_hold(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob = new_member("Bob")
        server.dispatch("POST", "/members/suspend", {"id": bob})
        self.assertEqual(hold(book_id, bob), (409, {"error": "the member is suspended"}))

    def test_member_cannot_have_more_holds_than_the_limit(self):
        bob = new_member("Bob")
        for i in range(config.MAX_HOLDS):
            book_id = new_book("B%d" % i)
            lend(book_id, new_member("Owner%d" % i))
            self.assertEqual(hold(book_id, bob)[0], 201)
        extra = new_book("Extra")
        lend(extra, new_member("Owner"))
        self.assertEqual(
            hold(extra, bob),
            (409, {"error": "the member has too many holds"}),
        )

    def test_holds_limit_follows_config(self):
        old = config.MAX_HOLDS
        config.MAX_HOLDS = 1
        try:
            bob = new_member("Bob")
            first, second = new_book("A"), new_book("B")
            lend(first, new_member("Ada"))
            lend(second, new_member("Cy"))
            self.assertEqual(hold(first, bob)[0], 201)
            self.assertEqual(hold(second, bob)[0], 409)
        finally:
            config.MAX_HOLDS = old

    def test_get_holds_lists_the_queue_oldest_first(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        hold(book_id, cy)
        status, items = queue(book_id)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(i["book_id"], i["member_id"], i["position"]) for i in items],
            [(book_id, bob, 1), (book_id, cy, 2)],
        )

    def test_get_holds_unknown_book_is_404(self):
        self.assertEqual(queue(99), (404, {"error": "no such book"}))

    def test_cancel_removes_the_hold_and_renumbers(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        hold(book_id, cy)
        status, data = server.dispatch(
            "POST", "/holds/cancel", {"book_id": book_id, "member_id": bob}
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["book_id"], book_id)
        self.assertEqual(data["member_id"], bob)
        _, items = queue(book_id)
        self.assertEqual([(i["member_id"], i["position"]) for i in items], [(cy, 1)])

    def test_cancel_unknown_hold_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/holds/cancel", {"book_id": 1, "member_id": 1}),
            (404, {"error": "no such hold"}),
        )

    def test_return_names_the_next_member(self):
        book_id = new_book()
        ada = new_member("Ada")
        lend(book_id, ada)
        bob = new_member("Bob")
        hold(book_id, bob)
        status, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(data["next_member"], bob)
        self.assertEqual(data["book_id"], book_id)

    def test_return_with_no_queue_gives_null_next_member(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        _, data = server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertIsNone(data["next_member"])

    def test_book_on_hold_is_lent_only_to_first_in_queue(self):
        book_id = new_book()
        ada = new_member("Ada")
        lend(book_id, ada)
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        hold(book_id, cy)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(
            lend(book_id, cy),
            (409, {"error": "the book is on hold for another member"}),
        )
        self.assertIsNone(models.find_loan(book_id))

    def test_first_in_queue_borrows_and_the_hold_ends(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        hold(book_id, cy)
        server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(lend(book_id, bob)[0], 201)
        _, items = queue(book_id)
        self.assertEqual([i["member_id"] for i in items], [cy])
        self.assertEqual(items[0]["position"], 1)

    def test_book_with_no_queue_can_be_lent_to_anyone(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        server.dispatch("POST", "/returns", {"book_id": book_id})
        self.assertEqual(lend(book_id, new_member("Bob"))[0], 201)

    def test_cli_holds_lists_queue(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob, cy = new_member("Bob"), new_member("Cy")
        hold(book_id, bob)
        hold(book_id, cy)
        code, lines = run_cli("holds", str(book_id))
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("1  member %d" % bob), lines)
        self.assertTrue(lines[1].startswith("2  member %d" % cy), lines)

    def test_cli_holds_says_no_holds(self):
        book_id = new_book()
        code, lines = run_cli("holds", str(book_id))
        self.assertEqual(code, 0)
        self.assertTrue(lines and lines[0].startswith("no holds"), lines)

    def test_cli_holds_unknown_book_returns_1(self):
        code, lines = run_cli("holds", "99")
        self.assertEqual(code, 1)
        self.assertTrue(lines and lines[0].startswith("no such book"), lines)

    def test_cli_hold_prints_position(self):
        book_id = new_book()
        lend(book_id, new_member("Ada"))
        bob = new_member("Bob")
        code, lines = run_cli("hold", str(book_id), str(bob))
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("hold 1"), lines)

    def test_cli_hold_refused_prints_message_and_returns_1(self):
        book_id = new_book()
        code, lines = run_cli("hold", str(book_id), str(new_member()))
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("the book is available"), lines)

    def test_cli_commands_have_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(l.strip().startswith("holds:") for l in lines), lines)
        self.assertTrue(any(l.strip().startswith("hold:") for l in lines), lines)
