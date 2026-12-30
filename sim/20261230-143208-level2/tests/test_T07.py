"""Change and remove books (T07)."""

import io
import unittest

from shelf import cli, config, models, server


class TestUpdateBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.limit = config.MAX_TITLE_LENGTH
        self.addCleanup(setattr, config, "MAX_TITLE_LENGTH", self.limit)
        self.dune = server.dispatch("POST", "/books", {
            "title": "Dune", "author": "Herbert", "tags": ["sf"]})[1]

    def test_change_title_author_and_tags(self):
        status, book = server.dispatch("POST", "/books/update", {
            "id": self.dune["id"], "title": "Dune Messiah", "author": "F. Herbert",
            "tags": ["SF", "Classic"]})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], self.dune["id"])
        self.assertEqual(book["title"], "Dune Messiah")
        self.assertEqual(book["author"], "F. Herbert")
        self.assertEqual(book["tags"], ["sf", "classic"])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune Messiah")

    def test_only_the_given_fields_change(self):
        status, book = server.dispatch("POST", "/books/update", {
            "id": self.dune["id"], "author": "Frank Herbert"})
        self.assertEqual(status, 200)
        self.assertEqual((book["title"], book["author"], book["tags"]),
                         ("Dune", "Frank Herbert", ["sf"]))

    def test_no_such_book(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {
            "id": 99, "title": "X"}), (404, {"error": "no such book"}))

    def test_nothing_to_change(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": self.dune["id"]}),
                         (400, {"error": "nothing to change"}))

    def test_empty_title_or_author_is_refused_and_nothing_changes(self):
        for body in ({"title": ""}, {"author": ""}, {"title": "New", "author": ""}):
            body["id"] = self.dune["id"]
            status, data = server.dispatch("POST", "/books/update", body)
            self.assertEqual((status, data), (400, {"error": "title and author are needed"}))
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune")

    def test_title_too_long_is_refused_and_nothing_changes(self):
        config.MAX_TITLE_LENGTH = 5
        status, data = server.dispatch("POST", "/books/update", {
            "id": self.dune["id"], "title": "Too long", "author": "Someone else"})
        self.assertEqual((status, data), (400, {"error": "the title is too long"}))
        book = models.find_book(self.dune["id"])
        self.assertEqual((book.title, book.author), ("Dune", "Herbert"))

    def test_bad_tags_are_refused_and_nothing_changes(self):
        status, data = server.dispatch("POST", "/books/update", {
            "id": self.dune["id"], "title": "Changed", "tags": ["two words"]})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "tags must be a list of words")
        book = models.find_book(self.dune["id"])
        self.assertEqual((book.title, book.tags), ("Dune", ["sf"]))

    def test_rename_from_the_command_line(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["rename-book", str(self.dune["id"]), "Dune", "Messiah"], out), 0)
        self.assertIn("renamed book %d" % self.dune["id"], out.getvalue())
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune Messiah")

    def test_rename_errors_from_the_command_line(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["rename-book", "99", "X"], out), 1)
        self.assertIn("no such book", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["rename-book", str(self.dune["id"])], out), 1)
        self.assertIn("title and author are needed", out.getvalue())
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune")

    def test_rename_title_too_long_from_the_command_line(self):
        config.MAX_TITLE_LENGTH = 3
        out = io.StringIO()
        self.assertEqual(cli.main(["rename-book", str(self.dune["id"]), "Too", "long"], out), 1)
        self.assertIn("the title is too long", out.getvalue())


class TestRemoveBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.limit = config.KEEP_REMOVED
        self.addCleanup(setattr, config, "KEEP_REMOVED", self.limit)
        self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})[1]
        self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})[1]

    def test_remove_returns_the_book_and_it_leaves_the_lists(self):
        status, book = server.dispatch("POST", "/books/remove", {"id": self.dune["id"]})
        self.assertEqual(status, 200)
        self.assertEqual((book["id"], book["title"]), (self.dune["id"], "Dune"))
        ids = [b["id"] for b in server.dispatch("GET", "/books")[1]]
        self.assertEqual(ids, [self.emma["id"]])
        self.assertEqual(server.dispatch("POST", "/books/update", {
            "id": self.dune["id"], "title": "X"})[0], 404)

    def test_removing_twice_is_not_found(self):
        server.dispatch("POST", "/books/remove", {"id": self.dune["id"]})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": self.dune["id"]}),
                         (404, {"error": "no such book"}))

    def test_unknown_book_is_not_found(self):
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 99}),
                         (404, {"error": "no such book"}))

    def test_a_lent_book_is_not_removed(self):
        models.lend(self.dune["id"], models.add_member("Ada").id)
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": self.dune["id"]}),
                         (409, {"error": "the book is out"}))
        self.assertIsNotNone(models.find_book(self.dune["id"]))

    def test_removed_books_latest_first(self):
        server.dispatch("POST", "/books/remove", {"id": self.dune["id"]})
        server.dispatch("POST", "/books/remove", {"id": self.emma["id"]})
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Emma", "Dune"])

    def test_only_the_latest_keep_removed_are_kept(self):
        config.KEEP_REMOVED = 2
        ids = [server.dispatch("POST", "/books", {"title": "T%d" % i, "author": "A"})[1]["id"]
               for i in range(4)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        data = server.dispatch("GET", "/books/removed")[1]
        self.assertEqual([b["title"] for b in data], ["T3", "T2"])

    def test_ids_are_never_given_again(self):
        server.dispatch("POST", "/books/remove", {"id": self.emma["id"]})
        new = server.dispatch("POST", "/books", {"title": "New", "author": "Someone"})[1]
        self.assertEqual(new["id"], self.emma["id"] + 1)
        self.assertNotIn(new["id"], [self.dune["id"], self.emma["id"]])

    def test_remove_from_the_command_line(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["remove-book", str(self.dune["id"])], out), 0)
        self.assertIn("removed book %d" % self.dune["id"], out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["remove-book", str(self.dune["id"])], out), 1)
        self.assertIn("no such book", out.getvalue())

    def test_remove_a_lent_book_from_the_command_line(self):
        models.lend(self.emma["id"], models.add_member("Ada").id)
        out = io.StringIO()
        self.assertEqual(cli.main(["remove-book", str(self.emma["id"])], out), 1)
        self.assertIn("the book is out", out.getvalue())

    def test_each_new_command_has_a_help_text(self):
        for name in ["remove-book", "rename-book"]:
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
