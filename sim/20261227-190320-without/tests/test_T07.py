import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


class TestChangeAndRemoveBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post(self, path, body):
        return server.dispatch("POST", path, body)

    def add(self, title="Dune", author="Herbert"):
        return self.post("/books", {"title": title, "author": author})[1]

    def cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue()

    def test_update_changes_given_fields_only(self):
        book = self.add()
        status, data = self.post("/books/update", {"id": book["id"], "author": "F. Herbert"})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(data["author"], "F. Herbert")
        status, data = self.post("/books/update", {"id": book["id"], "tags": ["SciFi", "sciFi"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["tags"], ["scifi"])
        self.assertEqual(data["author"], "F. Herbert")

    def test_update_errors(self):
        book = self.add()
        bid = book["id"]
        self.assertEqual(self.post("/books/update", {"id": 99, "title": "X"}),
                         (404, {"error": "no such book"}))
        self.assertEqual(self.post("/books/update", {"id": bid}),
                         (400, {"error": "nothing to change"}))
        self.assertEqual(self.post("/books/update", {"id": bid, "title": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(self.post("/books/update", {"id": bid, "author": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(self.post("/books/update", {"id": bid, "title": "x" * 201}),
                         (400, {"error": "the title is too long"}))
        self.assertEqual(self.post("/books/update", {"id": bid, "title": "New", "author": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(self.post("/books/update", {"id": bid, "tags": "x"}),
                         (400, {"error": "tags must be a list of words"}))
        # a 400 changes nothing
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune")
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["author"], "Herbert")

    def test_remove_takes_book_off_the_lists(self):
        book = self.add()
        status, data = self.post("/books/remove", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(server.dispatch("GET", "/books")[1], [])
        self.assertEqual(server.dispatch("GET", "/authors")[1], [])
        self.assertEqual(self.post("/books/remove", {"id": book["id"]}),
                         (404, {"error": "no such book"}))
        self.assertEqual(self.post("/books/update", {"id": book["id"], "title": "X"}),
                         (404, {"error": "no such book"}))

    def test_lent_book_is_not_removed(self):
        book = self.add()
        self.post("/members", {"name": "Ada"})
        self.assertEqual(self.post("/loans", {"book_id": book["id"], "member_id": 1})[0], 201)
        self.assertEqual(self.post("/books/remove", {"id": book["id"]}),
                         (409, {"error": "the book is out"}))
        self.assertEqual(len(server.dispatch("GET", "/books")[1]), 1)

    def test_ids_are_never_given_twice(self):
        first = self.add()
        self.post("/books/remove", {"id": first["id"]})
        second = self.add("Emma", "Austen")
        self.assertEqual(second["id"], 2)
        self.assertNotEqual(second["id"], first["id"])

    def test_removed_list_latest_first_and_capped(self):
        with mock.patch.object(config, "KEEP_REMOVED", 2):
            ids = [self.add("T%d" % i)["id"] for i in range(3)]
            for book_id in ids:
                self.post("/books/remove", {"id": book_id})
            status, data = server.dispatch("GET", "/books/removed")
            self.assertEqual(status, 200)
            self.assertEqual([b["id"] for b in data], [ids[2], ids[1]])
            self.assertEqual(data[0]["title"], "T2")

    def test_removed_list_default_cap_is_ten(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        for i in range(12):
            book_id = self.add("T%d" % i)["id"]
            self.post("/books/remove", {"id": book_id})
        data = server.dispatch("GET", "/books/removed")[1]
        self.assertEqual(len(data), 10)
        self.assertEqual(data[0]["title"], "T11")

    def test_cli_remove_book(self):
        self.add()
        self.post("/members", {"name": "Ada"})
        self.post("/loans", {"book_id": 1, "member_id": 1})
        code, text = self.cli("remove-book", "1")
        self.assertEqual(code, 1)
        self.assertIn("the book is out", text)
        self.post("/returns", {"book_id": 1})
        code, text = self.cli("remove-book", "1")
        self.assertEqual(code, 0)
        self.assertIn("removed book 1", text)
        code, text = self.cli("remove-book", "1")
        self.assertEqual(code, 1)
        self.assertIn("no such book", text)
        self.assertEqual(self.cli("remove-book", "x")[0], 1)

    def test_cli_rename_book(self):
        self.add()
        code, text = self.cli("rename-book", "1", "The", "Big", "Dune")
        self.assertEqual(code, 0)
        self.assertIn("renamed book 1", text)
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "The Big Dune")
        code, text = self.cli("rename-book", "9", "X")
        self.assertEqual(code, 1)
        self.assertIn("no such book", text)
        code, text = self.cli("rename-book", "1", "x" * 201)
        self.assertEqual(code, 1)
        self.assertIn("the title is too long", text)
        self.assertEqual(self.cli("rename-book", "1")[0], 1)
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "The Big Dune")

    def test_help_lists_new_commands(self):
        code, text = self.cli()
        self.assertEqual(code, 2)
        self.assertIn("remove-book", text)
        self.assertIn("rename-book", text)


if __name__ == "__main__":
    unittest.main()
