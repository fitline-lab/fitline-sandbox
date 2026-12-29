import io
import unittest

from shelf import cli, config, models, server


class TestChangeAndRemoveBooks(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_keep = config.KEEP_REMOVED

    def tearDown(self):
        config.KEEP_REMOVED = self.old_keep

    def add_book(self, title="Dune", author="Herbert", tags=None):
        body = {"title": title, "author": author}
        if tags is not None:
            body["tags"] = tags
        return server.dispatch("POST", "/books", body)[1]

    def run_cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue().strip()

    # POST /books/update

    def test_update_changes_title_author_and_tags(self):
        book = self.add_book(tags=["sci-fi"])
        status, answer = server.dispatch("POST", "/books/update", {
            "id": book["id"], "title": "Dune Messiah", "author": "F. Herbert",
            "tags": ["Classic"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], book["id"])
        self.assertEqual(answer["title"], "Dune Messiah")
        self.assertEqual(answer["author"], "F. Herbert")
        self.assertEqual(answer["tags"], ["classic"])

    def test_update_changes_only_the_given_fields(self):
        book = self.add_book(tags=["sci-fi"])
        status, answer = server.dispatch("POST", "/books/update", {
            "id": book["id"], "author": "Frank Herbert",
        })
        self.assertEqual(status, 200)
        self.assertEqual(answer["title"], "Dune")
        self.assertEqual(answer["author"], "Frank Herbert")
        self.assertEqual(answer["tags"], ["sci-fi"])

    def test_update_unknown_book_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": 99, "title": "X"}),
            (404, {"error": "no such book"}),
        )

    def test_update_without_fields_is_400(self):
        book = self.add_book()
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": book["id"]}),
            (400, {"error": "nothing to change"}),
        )

    def test_update_with_empty_title_or_author_is_400_and_changes_nothing(self):
        book = self.add_book()
        for body in ({"title": ""}, {"author": ""}):
            body = dict(body, id=book["id"])
            self.assertEqual(
                server.dispatch("POST", "/books/update", body),
                (400, {"error": "title and author are needed"}),
            )
        self.assertEqual(models.find_book(book["id"]).title, "Dune")
        self.assertEqual(models.find_book(book["id"]).author, "Herbert")

    def test_update_with_long_title_is_400_and_changes_nothing(self):
        book = self.add_book()
        status, answer = server.dispatch("POST", "/books/update", {
            "id": book["id"], "title": "x" * (config.MAX_TITLE_LENGTH + 1),
            "tags": ["ok"],
        })
        self.assertEqual(status, 400)
        self.assertEqual(answer, {"error": "the title is too long"})
        self.assertEqual(models.find_book(book["id"]).title, "Dune")
        self.assertEqual(models.find_book(book["id"]).tags, [])

    def test_update_with_bad_tags_is_400_and_changes_nothing(self):
        book = self.add_book()
        status, answer = server.dispatch("POST", "/books/update", {
            "id": book["id"], "title": "Changed", "tags": "not a list",
        })
        self.assertEqual(status, 400)
        self.assertEqual(models.find_book(book["id"]).title, "Dune")

    # POST /books/remove

    def test_remove_takes_the_book_off_the_shelf(self):
        book = self.add_book()
        status, answer = server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], book["id"])
        self.assertIsNone(models.find_book(book["id"]))
        status, books = server.dispatch("GET", "/books")
        self.assertNotIn(book["id"], [b["id"] for b in books])

    def test_removed_book_is_not_found_or_removed_again(self):
        book = self.add_book()
        server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(
            server.dispatch("POST", "/books/remove", {"id": book["id"]}),
            (404, {"error": "no such book"}),
        )
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": book["id"], "title": "X"}),
            (404, {"error": "no such book"}),
        )

    def test_lent_book_is_not_removed(self):
        book = self.add_book()
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 1})
        self.assertEqual(
            server.dispatch("POST", "/books/remove", {"id": book["id"]}),
            (409, {"error": "the book is out"}),
        )
        self.assertIsNotNone(models.find_book(book["id"]))

    def test_removed_books_are_listed_latest_first(self):
        first = self.add_book("First")
        second = self.add_book("Second")
        server.dispatch("POST", "/books/remove", {"id": first["id"]})
        server.dispatch("POST", "/books/remove", {"id": second["id"]})
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in removed], [second["id"], first["id"]])
        self.assertEqual(removed[0]["title"], "Second")

    def test_only_the_latest_removed_books_are_kept(self):
        config.KEEP_REMOVED = 2
        ids = [self.add_book("Book %d" % n)["id"] for n in range(3)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual([b["id"] for b in removed], [ids[2], ids[1]])

    def test_removed_books_are_kept_up_to_the_setting_default(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        ids = [self.add_book("Book %d" % n)["id"] for n in range(12)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(removed), 10)
        self.assertEqual(removed[0]["id"], ids[-1])

    def test_removed_book_id_is_never_given_again(self):
        first = self.add_book("First")
        server.dispatch("POST", "/books/remove", {"id": first["id"]})
        second = self.add_book("Second")
        self.assertGreater(second["id"], first["id"])
        self.assertEqual(
            server.dispatch("POST", "/books/update", {"id": first["id"], "title": "X"}),
            (404, {"error": "no such book"}),
        )

    # command line

    def test_remove_book_command(self):
        book = self.add_book()
        self.assertEqual(self.run_cli("remove-book", str(book["id"])),
                         (0, "removed book %d" % book["id"]))
        self.assertEqual(self.run_cli("remove-book", str(book["id"])),
                         (1, "no such book"))

    def test_remove_book_command_refuses_a_lent_book(self):
        book = self.add_book()
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 1})
        self.assertEqual(self.run_cli("remove-book", str(book["id"])),
                         (1, "the book is out"))

    def test_rename_book_command_joins_the_words(self):
        book = self.add_book()
        self.assertEqual(self.run_cli("rename-book", str(book["id"]), "Dune", "Messiah"),
                         (0, "renamed book %d" % book["id"]))
        self.assertEqual(models.find_book(book["id"]).title, "Dune Messiah")

    def test_rename_book_command_errors(self):
        book = self.add_book()
        self.assertEqual(self.run_cli("rename-book", "99", "X"), (1, "no such book"))
        self.assertEqual(self.run_cli("rename-book", str(book["id"])),
                         (1, "title and author are needed"))
        self.assertEqual(models.find_book(book["id"]).title, "Dune")

    def test_commands_have_help_text(self):
        for name in ("remove-book", "rename-book"):
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
