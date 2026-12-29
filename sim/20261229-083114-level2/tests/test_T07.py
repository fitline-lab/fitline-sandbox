"""Change and remove books: the data, the routes and the command line."""

import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestBookChangeData(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_ids_are_never_given_twice(self):
        first = models.add_book("A", "x")
        second = models.add_book("B", "x")
        models.remove_book(second.id)
        third = models.add_book("C", "x")
        self.assertEqual([first.id, second.id, third.id], [1, 2, 3])

    def test_update_changes_only_the_given_fields(self):
        book = models.add_book("Dune", "Herbert", tags=["sf"])
        models.update_book(book.id, {"title": "Dune Messiah"})
        self.assertEqual((book.title, book.author, book.tags), ("Dune Messiah", "Herbert", ["sf"]))
        models.update_book(book.id, {"author": "F. Herbert", "tags": ["SF", "classic"]})
        self.assertEqual((book.author, book.tags), ("F. Herbert", ["sf", "classic"]))

    def test_update_with_no_changes_is_refused(self):
        book = models.add_book("Dune", "Herbert")
        with self.assertRaisesRegex(ValueError, "^nothing to change$"):
            models.update_book(book.id, {})

    def test_update_of_no_such_book_is_refused(self):
        with self.assertRaisesRegex(LookupError, "^no such book$"):
            models.update_book(9, {"title": "x"})

    def test_bad_update_changes_nothing(self):
        book = models.add_book("Dune", "Herbert", tags=["sf"])
        with self.assertRaisesRegex(ValueError, "^title and author are needed$"):
            models.update_book(book.id, {"title": "New", "author": ""})
        with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
            models.update_book(book.id, {"title": "New", "tags": ["two words"]})
        self.assertEqual((book.title, book.author, book.tags), ("Dune", "Herbert", ["sf"]))

    def test_remove_takes_the_book_off_the_shelves(self):
        book = models.add_book("Dune", "Herbert")
        self.assertIs(models.remove_book(book.id), book)
        self.assertIsNone(models.find_book(book.id))
        self.assertEqual(models.removed_books(), [book])

    def test_remove_of_no_such_book_gives_none(self):
        self.assertIsNone(models.remove_book(3))

    def test_a_lent_book_is_not_removed(self):
        book = models.add_book("Dune", "Herbert")
        models.lend(book.id, models.add_member("Ann").id)
        with self.assertRaisesRegex(models.BookOut, "^the book is out$"):
            models.remove_book(book.id)
        self.assertIs(models.find_book(book.id), book)

    def test_removing_a_book_drops_its_holds(self):
        book = models.add_book("Dune", "Herbert")
        models.add_hold(book.id, 1)
        models.remove_book(book.id)
        self.assertEqual(models.HOLDS, [])

    def test_only_the_latest_removed_books_are_kept(self):
        old = config.KEEP_REMOVED
        config.KEEP_REMOVED = 2
        try:
            for title in ["A", "B", "C"]:
                models.remove_book(models.add_book(title, "x").id)
            self.assertEqual([b.title for b in models.removed_books()], ["C", "B"])
        finally:
            config.KEEP_REMOVED = old

    def test_removed_books_store_is_in_stores(self):
        self.assertIn(models.REMOVED_BOOKS, models.STORES)
        self.assertIn(models.ISSUED_BOOK_IDS, models.STORES)

    def test_reset_empties_removed_books(self):
        models.remove_book(models.add_book("Dune", "Herbert").id)
        models.reset()
        self.assertEqual(models.removed_books(), [])


class TestBookChangeRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add(self, title="Dune", author="Herbert", **extra):
        body = dict({"title": title, "author": author}, **extra)
        return server.dispatch("POST", "/books", body)[1]["id"]

    def test_update_answers_the_book(self):
        book_id = self.add()
        status, book = server.dispatch("POST", "/books/update",
                                       {"id": book_id, "title": "Dune Messiah", "tags": ["sf"]})
        self.assertEqual(status, 200)
        self.assertEqual((book["id"], book["title"], book["author"], book["tags"]),
                         (book_id, "Dune Messiah", "Herbert", ["sf"]))

    def test_update_errors(self):
        book_id = self.add()
        post = lambda body: server.dispatch("POST", "/books/update", body)
        self.assertEqual(post({"id": 99, "title": "x"}), (404, {"error": "no such book"}))
        self.assertEqual(post({"id": book_id}), (400, {"error": "nothing to change"}))
        self.assertEqual(post({"id": book_id, "title": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(post({"id": book_id, "author": ""}),
                         (400, {"error": "title and author are needed"}))
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(post({"id": book_id, "title": long_title}),
                         (400, {"error": "the title is too long"}))
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune")

    def test_remove_answers_the_book_and_it_leaves_the_lists(self):
        book_id = self.add()
        status, book = server.dispatch("POST", "/books/remove", {"id": book_id})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], book_id)
        self.assertEqual(server.dispatch("GET", "/books")[1], [])
        self.assertEqual(server.dispatch("GET", "/isbn?isbn=1")[0], 404)
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book_id}),
                         (404, {"error": "no such book"}))

    def test_a_lent_book_stays(self):
        book_id = self.add()
        member_id = server.dispatch("POST", "/members", {"name": "Ann"})[1]["id"]
        server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member_id})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book_id}),
                         (409, {"error": "the book is out"}))
        self.assertEqual(len(server.dispatch("GET", "/books")[1]), 1)

    def test_removed_books_latest_first(self):
        first = self.add("A")
        self.add("B")
        server.dispatch("POST", "/books/remove", {"id": first})
        second = server.dispatch("GET", "/books")[1][0]["id"]
        server.dispatch("POST", "/books/remove", {"id": second})
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in removed], ["B", "A"])

    def test_removed_books_are_capped(self):
        old = config.KEEP_REMOVED
        config.KEEP_REMOVED = 1
        try:
            for title in ["A", "B"]:
                server.dispatch("POST", "/books/remove", {"id": self.add(title)})
            removed = server.dispatch("GET", "/books/removed")[1]
            self.assertEqual([b["title"] for b in removed], ["B"])
        finally:
            config.KEEP_REMOVED = old

    def test_new_books_after_a_removal_get_new_ids(self):
        removed_id = self.add("A")
        server.dispatch("POST", "/books/remove", {"id": removed_id})
        self.assertNotEqual(self.add("B"), removed_id)


class TestBookChangeCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_book(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("remove-book", "1"), (0, ["removed book 1"]))
        self.assertEqual(models.BOOKS, [])

    def test_remove_book_errors(self):
        self.assertEqual(run_cli("remove-book", "7")[0], 1)
        self.assertIn("no such book", run_cli("remove-book", "7")[1])
        models.add_book("Dune", "Herbert")
        models.lend(1, models.add_member("Ann").id)
        self.assertEqual(run_cli("remove-book", "1"), (1, ["the book is out"]))
        self.assertEqual(len(models.BOOKS), 1)

    def test_rename_book_joins_the_title_words(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("rename-book", "1", "Dune", "Messiah"), (0, ["renamed book 1"]))
        self.assertEqual(models.find_book(1).title, "Dune Messiah")

    def test_rename_book_errors(self):
        models.add_book("Dune", "Herbert")
        code, lines = run_cli("rename-book", "7", "X")
        self.assertEqual((code, lines), (1, ["no such book"]))
        code, lines = run_cli("rename-book", "1")
        self.assertEqual((code, lines), (1, ["title and author are needed"]))
        self.assertEqual(models.find_book(1).title, "Dune")

    def test_commands_have_help_text(self):
        for name in ["remove-book", "rename-book"]:
            with self.subTest(command=name):
                self.assertTrue(cli.COMMANDS[name][1])
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("remove-book") for line in lines))
        self.assertTrue(any(line.strip().startswith("rename-book") for line in lines))


if __name__ == "__main__":
    unittest.main()
