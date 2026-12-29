import io
import unittest

from shelf import cli, config, models, server


class TestChangeAndRemoveBooks(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_keep = config.KEEP_REMOVED
        self.old_max_title = config.MAX_TITLE_LENGTH

    def tearDown(self):
        config.KEEP_REMOVED = self.old_keep
        config.MAX_TITLE_LENGTH = self.old_max_title

    def add(self, title="Dune", author="Herbert"):
        return server.dispatch("POST", "/books", {"title": title, "author": author})[1]

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_update_changes_given_fields_only(self):
        book = self.add()
        status, data = server.dispatch("POST", "/books/update", {"id": book["id"], "author": "F. Herbert", "tags": ["SF"]})
        self.assertEqual(status, 200)
        self.assertEqual((data["title"], data["author"], data["tags"]), ("Dune", "F. Herbert", ["sf"]))
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["author"], "F. Herbert")

    def test_update_errors_change_nothing(self):
        book = self.add()
        bid = book["id"]
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 99, "title": "X"}), (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid}), (400, {"error": "nothing to change"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "title": ""}), (400, {"error": "title and author are needed"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "author": ""}), (400, {"error": "title and author are needed"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "title": "x" * 201}), (400, {"error": "the title is too long"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": bid, "title": "New", "tags": "bad"})[0], 400)
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune")
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_remove_and_removed_list(self):
        first = self.add("A", "x")
        second = self.add("B", "y")
        status, data = server.dispatch("POST", "/books/remove", {"id": first["id"]})
        self.assertEqual((status, data["title"]), (200, "A"))
        self.assertEqual([b["id"] for b in server.dispatch("GET", "/books")[1]], [second["id"]])
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": first["id"]}), (404, {"error": "no such book"}))
        server.dispatch("POST", "/books/remove", {"id": second["id"]})
        self.assertEqual([b["title"] for b in server.dispatch("GET", "/books/removed")[1]], ["B", "A"])

    def test_lent_book_is_not_removed(self):
        book = self.add()
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 1})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}), (409, {"error": "the book is out"}))
        self.assertEqual(len(models.BOOKS), 1)
        self.assertEqual(server.dispatch("GET", "/books/removed"), (200, []))

    def test_removed_list_keeps_only_the_latest(self):
        config.KEEP_REMOVED = 2
        ids = [self.add(str(i), "a")["id"] for i in range(3)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual([b["title"] for b in server.dispatch("GET", "/books/removed")[1]], ["2", "1"])

    def test_ids_are_never_given_twice(self):
        first = self.add("A", "x")
        second = self.add("B", "y")
        server.dispatch("POST", "/books/remove", {"id": second["id"]})
        third = self.add("C", "z")
        self.assertEqual((first["id"], second["id"], third["id"]), (1, 2, 3))

    def test_cli_remove_book(self):
        book = self.add()
        self.assertEqual(self.run_cli("remove-book", str(book["id"])), (0, "removed book 1\n"))
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "no such book\n"))
        self.assertEqual(self.run_cli("remove-book", "x"), (1, "no such book\n"))

    def test_cli_remove_book_when_out(self):
        book = self.add()
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 1})
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "the book is out\n"))

    def test_cli_rename_book(self):
        self.add()
        self.assertEqual(self.run_cli("rename-book", "1", "Dune", "Messiah"), (0, "renamed book 1\n"))
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune Messiah")
        self.assertEqual(self.run_cli("rename-book", "1"), (1, "title and author are needed\n"))
        self.assertEqual(self.run_cli("rename-book", "9", "X"), (1, "no such book\n"))

    def test_cli_help_lists_new_commands(self):
        code, text = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("remove-book", text)
        self.assertIn("rename-book", text)

    def test_reset_clears_removed_books(self):
        self.add()
        server.dispatch("POST", "/books/remove", {"id": 1})
        models.reset()
        self.assertEqual(server.dispatch("GET", "/books/removed"), (200, []))
        self.assertEqual(self.add()["id"], 1)


if __name__ == "__main__":
    unittest.main()
