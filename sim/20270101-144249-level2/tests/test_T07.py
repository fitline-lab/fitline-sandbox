import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


class TestUpdateBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = models.add_book("Dune", "Herbert", tags=["classic"])

    def test_change_title_keeps_the_rest(self):
        status, data = server.dispatch("POST", "/books/update", {"id": 1, "title": "Dune Messiah"})
        self.assertEqual(status, 200)
        self.assertEqual(data["title"], "Dune Messiah")
        self.assertEqual(data["author"], "Herbert")
        self.assertEqual(data["tags"], ["classic"])

    def test_change_author_and_tags(self):
        status, data = server.dispatch("POST", "/books/update", {
            "id": 1, "author": "Frank Herbert", "tags": [" SciFi ", "scifi"]
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["author"], "Frank Herbert")
        self.assertEqual(data["tags"], ["scifi"])
        self.assertEqual(self.book.title, "Dune")

    def test_unknown_id(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 9, "title": "X"}),
                         (404, {"error": "no such book"}))

    def test_nothing_to_change(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 1}),
                         (400, {"error": "nothing to change"}))

    def test_empty_title_or_author(self):
        for body in ({"id": 1, "title": ""}, {"id": 1, "author": ""}):
            self.assertEqual(server.dispatch("POST", "/books/update", body),
                             (400, {"error": "title and author are needed"}))

    def test_title_too_long(self):
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 1, "title": long_title}),
                         (400, {"error": "the title is too long"}))

    def test_bad_tags_change_nothing(self):
        status, data = server.dispatch("POST", "/books/update", {
            "id": 1, "title": "New", "tags": "not a list"
        })
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(self.book.title, "Dune")
        self.assertEqual(self.book.tags, ["classic"])

    def test_bad_author_changes_nothing(self):
        server.dispatch("POST", "/books/update", {"id": 1, "title": "New", "author": ""})
        self.assertEqual(self.book.title, "Dune")


class TestRemoveBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.book = models.add_book("Dune", "Herbert")

    def test_remove_takes_it_off_the_lists(self):
        status, data = server.dispatch("POST", "/books/remove", {"id": 1})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], 1)
        self.assertEqual(data["title"], "Dune")
        status, books = server.dispatch("GET", "/books")
        self.assertEqual(books, [])
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 1, "title": "X"})[0], 404)
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 1}),
                         (404, {"error": "no such book"}))

    def test_unknown_id(self):
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 7}),
                         (404, {"error": "no such book"}))

    def test_lent_book_stays(self):
        models.lend(1, 1)
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 1}),
                         (409, {"error": "the book is out"}))
        self.assertIn(self.book, models.BOOKS)
        self.assertEqual(models.REMOVED_BOOKS, [])

    def test_removed_list_latest_first(self):
        models.add_book("Emma", "Austen")
        server.dispatch("POST", "/books/remove", {"id": 1})
        server.dispatch("POST", "/books/remove", {"id": 2})
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Emma", "Dune"])

    def test_removed_list_keeps_only_the_latest(self):
        for n in range(config.KEEP_REMOVED + 2):
            models.add_book("Book %d" % n, "A")
        for book_id in range(1, config.KEEP_REMOVED + 3):
            server.dispatch("POST", "/books/remove", {"id": book_id})
        _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(data), config.KEEP_REMOVED)
        self.assertEqual(data[0]["id"], config.KEEP_REMOVED + 2)

    def test_keep_removed_is_read_when_used(self):
        models.add_book("Emma", "Austen")
        with mock.patch.object(config, "KEEP_REMOVED", 1):
            server.dispatch("POST", "/books/remove", {"id": 1})
            server.dispatch("POST", "/books/remove", {"id": 2})
        _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual([b["id"] for b in data], [2])

    def test_ids_are_never_given_twice(self):
        server.dispatch("POST", "/books/remove", {"id": 1})
        status, new = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        self.assertEqual(status, 201)
        self.assertEqual(new["id"], 2)
        for n in range(config.KEEP_REMOVED + 1):
            server.dispatch("POST", "/books", {"title": "T%d" % n, "author": "A"})
        for book_id in range(2, 2 + config.KEEP_REMOVED + 1):
            server.dispatch("POST", "/books/remove", {"id": book_id})
        _, newest = server.dispatch("POST", "/books", {"title": "Last", "author": "A"})
        # Dune, Emma and KEEP_REMOVED + 1 more books came before this one.
        self.assertEqual(newest["id"], config.KEEP_REMOVED + 4)


class TestBookCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        models.add_book("Dune", "Herbert")

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().strip()

    def test_remove_book(self):
        code, text = self.run_cli("remove-book", "1")
        self.assertEqual((code, text), (0, "removed book 1"))
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "no such book"))

    def test_remove_lent_book(self):
        models.lend(1, 1)
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "the book is out"))
        self.assertEqual(len(models.BOOKS), 1)

    def test_remove_book_bad_id(self):
        self.assertEqual(self.run_cli("remove-book", "x"), (1, "no such book"))
        self.assertEqual(self.run_cli("remove-book"), (1, "no such book"))

    def test_rename_book(self):
        self.assertEqual(self.run_cli("rename-book", "1", "Dune", "Messiah"),
                         (0, "renamed book 1"))
        self.assertEqual(models.find_book(1).title, "Dune Messiah")
        self.assertEqual(models.find_book(1).author, "Herbert")

    def test_rename_book_errors(self):
        self.assertEqual(self.run_cli("rename-book", "5", "X"), (1, "no such book"))
        self.assertEqual(self.run_cli("rename-book", "1"), (1, "title and author are needed"))
        self.assertEqual(models.find_book(1).title, "Dune")

    def test_commands_have_help(self):
        for name in ("remove-book", "rename-book"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
