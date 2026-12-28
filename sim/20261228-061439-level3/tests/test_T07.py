import io
import unittest

from shelf import cli, config, models, server


def add_book(title="Dune", author="Herbert"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def add_member(name="Ada"):
    return server.dispatch("POST", "/members", {"name": name})[1]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestChangeBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_update_changes_given_fields_only(self):
        book = add_book()
        status, data = server.dispatch("POST", "/books/update", {
            "id": book["id"], "author": "Frank Herbert", "tags": ["SF"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(data["author"], "Frank Herbert")
        self.assertEqual(data["tags"], ["sf"])

    def test_update_validation_changes_nothing(self):
        book = add_book()
        bid = book["id"]
        self.assertEqual(server.dispatch("POST", "/books/update", {"title": "X"})[0], 400)
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 99, "title": "X"}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid}),
                         (400, {"error": "nothing to change"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "title": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "author": ""}),
                         (400, {"error": "title and author are needed"}))
        too_long = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "title": too_long}),
                         (400, {"error": "the title is too long"}))
        # A bad tag in the same request must not change the title either.
        self.assertEqual(server.dispatch("POST", "/books/update",
                                         {"id": bid, "title": "New", "tags": "sf"})[0], 400)
        self.assertEqual(models.find_book(bid).title, "Dune")

    def test_removed_book_leaves_the_lists_and_is_kept(self):
        book = add_book()
        status, data = server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(server.dispatch("GET", "/books")[1], [])
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/books/update",
                                         {"id": book["id"], "title": "X"}),
                         (404, {"error": "no such book"}))
        removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(removed[0], 200)
        self.assertEqual(removed[1][0]["id"], book["id"])

    def test_lent_book_cannot_be_removed(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (409, {"error": "the book is out"}))
        self.assertIsNotNone(models.find_book(book["id"]))

    def test_ids_are_never_given_twice(self):
        first = add_book("A")
        second = add_book("B")
        server.dispatch("POST", "/books/remove", {"id": second["id"]})
        third = add_book("C")
        self.assertNotIn(third["id"], (first["id"], second["id"]))
        self.assertGreater(third["id"], second["id"])

    def test_removed_list_keeps_latest_only(self):
        old_keep = config.KEEP_REMOVED
        config.KEEP_REMOVED = 2
        try:
            ids = [add_book("Book %d" % i)["id"] for i in range(3)]
            for book_id in ids:
                server.dispatch("POST", "/books/remove", {"id": book_id})
            listed = [b["id"] for b in server.dispatch("GET", "/books/removed")[1]]
            self.assertEqual(listed, [ids[2], ids[1]])
        finally:
            config.KEEP_REMOVED = old_keep

    def test_removing_drops_holds_on_the_book(self):
        book = add_book()
        ada = add_member("Ada")
        bo = add_member("Bo")
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": ada["id"]})
        server.dispatch("POST", "/holds", {"book_id": book["id"], "member_id": bo["id"]})
        server.dispatch("POST", "/returns", {"book_id": book["id"]})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]})[0], 200)
        self.assertEqual(models.holds_on(book["id"]), [])


class TestChangeBooksCli(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_book_command(self):
        book = add_book()
        code, out = run_cli("remove-book", str(book["id"]))
        self.assertEqual(code, 0)
        self.assertIn("removed book %d" % book["id"], out)
        code, out = run_cli("remove-book", str(book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("no such book", out)

    def test_remove_book_command_refuses_lent_book(self):
        book = add_book()
        member = add_member()
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        code, out = run_cli("remove-book", str(book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("the book is out", out)

    def test_rename_book_command_joins_words(self):
        book = add_book()
        code, out = run_cli("rename-book", str(book["id"]), "Dune", "Messiah")
        self.assertEqual(code, 0)
        self.assertIn("renamed book %d" % book["id"], out)
        self.assertEqual(models.find_book(book["id"]).title, "Dune Messiah")

    def test_rename_book_command_errors(self):
        book = add_book()
        code, out = run_cli("rename-book", "99", "X")
        self.assertEqual(code, 1)
        self.assertIn("no such book", out)
        code, out = run_cli("rename-book", str(book["id"]))
        self.assertEqual(code, 1)
        self.assertIn("title and author are needed", out)
        self.assertEqual(models.find_book(book["id"]).title, "Dune")


if __name__ == "__main__":
    unittest.main()
