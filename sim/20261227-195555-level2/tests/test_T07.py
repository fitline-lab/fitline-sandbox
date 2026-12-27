import io
import unittest

from shelf import cli, config, models, server


def add_book(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestChangeAndRemoveBooks(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")   # id 1
        self.emma = add_book("Emma", "Austen")    # id 2
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.member_id = member["id"]

    def titles(self):
        _, books = server.dispatch("GET", "/books")
        return [b["title"] for b in books]

    def lend(self, book_id):
        return server.dispatch("POST", "/loans",
                               {"book_id": book_id, "member_id": self.member_id})

    # HTTP: update

    def test_update_changes_title_and_author(self):
        status, book = server.dispatch(
            "POST", "/books/update", {"id": 1, "title": "Dune Messiah", "author": "Frank Herbert"})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], 1)
        self.assertEqual(book["title"], "Dune Messiah")
        self.assertEqual(book["author"], "Frank Herbert")
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["title"], "Dune Messiah")

    def test_update_changes_only_the_given_field(self):
        _, book = server.dispatch("POST", "/books/update", {"id": 1, "author": "F. Herbert"})
        self.assertEqual(book["title"], "Dune")
        self.assertEqual(book["author"], "F. Herbert")

    def test_update_tags(self):
        status, book = server.dispatch("POST", "/books/update", {"id": 2, "tags": ["Classic", "classic"]})
        self.assertEqual(status, 200)
        self.assertEqual(book["tags"], ["classic"])
        self.assertEqual(book["title"], "Emma")

    def test_update_unknown_id_is_404(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 99, "title": "X"}),
                         (404, {"error": "no such book"}))

    def test_update_with_nothing_to_change_is_400(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 1}),
                         (400, {"error": "nothing to change"}))

    def test_update_empty_title_or_author_is_400_and_changes_nothing(self):
        for body in ({"title": ""}, {"author": ""}, {"title": "New", "author": ""}):
            status, data = server.dispatch("POST", "/books/update", dict(body, id=1))
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": "title and author are needed"})
        _, book = server.dispatch("POST", "/books/update", {"id": 1, "title": "Dune"})
        self.assertEqual(book["title"], "Dune")
        self.assertEqual(book["author"], "Herbert")

    def test_update_title_too_long_is_400_and_changes_nothing(self):
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        status, data = server.dispatch(
            "POST", "/books/update", {"id": 1, "title": long_title, "author": "New"})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "the title is too long"})
        _, book = server.dispatch("POST", "/books/update", {"id": 1, "title": "Dune"})
        self.assertEqual(book["author"], "Herbert")

    def test_update_bad_tags_is_400_and_changes_nothing(self):
        status, data = server.dispatch(
            "POST", "/books/update", {"id": 1, "title": "New", "tags": ["two words"]})
        self.assertEqual(status, 400)
        self.assertIn("error", data)
        _, book = server.dispatch("POST", "/books/update", {"id": 1, "title": "Dune"})
        self.assertEqual(book["title"], "Dune")

    def test_update_a_lent_book_is_allowed(self):
        self.lend(1)
        status, book = server.dispatch("POST", "/books/update", {"id": 1, "title": "Dune II"})
        self.assertEqual(status, 200)
        self.assertIs(book["available"], False)

    # HTTP: remove

    def test_remove_takes_the_book_off_the_shelf(self):
        status, book = server.dispatch("POST", "/books/remove", {"id": 1})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], 1)
        self.assertEqual(book["title"], "Dune")
        self.assertEqual(self.titles(), ["Emma"])
        _, authors = server.dispatch("GET", "/authors")
        self.assertNotIn("Herbert", [a["author"] for a in authors])

    def test_remove_unknown_or_removed_is_404(self):
        server.dispatch("POST", "/books/remove", {"id": 1})
        for book_id in (1, 99):
            self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book_id}),
                             (404, {"error": "no such book"}))

    def test_remove_missing_id_is_404(self):
        self.assertEqual(server.dispatch("POST", "/books/remove", {}),
                         (404, {"error": "no such book"}))

    def test_remove_a_lent_book_is_409_and_it_stays(self):
        self.lend(1)
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 1}),
                         (409, {"error": "the book is out"}))
        self.assertEqual(self.titles(), ["Dune", "Emma"])

    def test_removed_book_leaves_the_reference_list(self):
        server.dispatch("POST", "/books/reference", {"id": 2, "reference": True})
        server.dispatch("POST", "/books/remove", {"id": 2})
        self.assertEqual(models.REFERENCE_BOOKS, [])
        _, refs = server.dispatch("GET", "/books?reference=yes")
        self.assertEqual(refs, [])

    def test_ids_are_never_given_twice(self):
        server.dispatch("POST", "/books/remove", {"id": 2})
        status, book = server.dispatch("POST", "/books", {"title": "New", "author": "X"})
        self.assertEqual(status, 201)
        self.assertEqual(book["id"], 3)
        _, emma_again = server.dispatch("POST", "/books/update", {"id": 2, "title": "E"})
        self.assertEqual(emma_again, {"error": "no such book"})

    def test_ids_are_not_reused_after_removing_the_latest(self):
        server.dispatch("POST", "/books/remove", {"id": 2})
        self.assertEqual(add_book("A", "B")["id"], 3)
        self.assertEqual(add_book("C", "D")["id"], 4)

    # HTTP: removed books

    def test_removed_books_latest_first(self):
        server.dispatch("POST", "/books/remove", {"id": 1})
        server.dispatch("POST", "/books/remove", {"id": 2})
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in removed], [2, 1])
        self.assertEqual([b["title"] for b in removed], ["Emma", "Dune"])

    def test_only_the_latest_keep_removed_are_kept(self):
        for i in range(config.KEEP_REMOVED + 3):
            add_book("Book %d" % i, "Someone")
        for book_id in range(1, config.KEEP_REMOVED + 4):
            server.dispatch("POST", "/books/remove", {"id": book_id})
        _, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(removed), config.KEEP_REMOVED)
        self.assertEqual(removed[0]["id"], config.KEEP_REMOVED + 3)
        self.assertNotIn(1, [b["id"] for b in removed])

    def test_keep_removed_is_read_when_used(self):
        old = config.KEEP_REMOVED
        config.KEEP_REMOVED = 1
        try:
            server.dispatch("POST", "/books/remove", {"id": 1})
            server.dispatch("POST", "/books/remove", {"id": 2})
        finally:
            config.KEEP_REMOVED = old
        _, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual([b["id"] for b in removed], [2])

    # command line

    def test_remove_book_command(self):
        code, lines = run_cli("remove-book", "2")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("removed book 2"))
        self.assertEqual(self.titles(), ["Dune"])

    def test_remove_book_command_errors(self):
        code, lines = run_cli("remove-book", "99")
        self.assertEqual((code, lines), (1, ["no such book"]))
        self.lend(1)
        code, lines = run_cli("remove-book", "1")
        self.assertEqual((code, lines), (1, ["the book is out"]))
        self.assertEqual(self.titles(), ["Dune", "Emma"])

    def test_rename_book_command_joins_the_title_words(self):
        code, lines = run_cli("rename-book", "1", "Dune", "Messiah")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("renamed book 1"))
        self.assertEqual(self.titles(), ["Dune Messiah", "Emma"])

    def test_rename_book_command_errors(self):
        self.assertEqual(run_cli("rename-book", "99", "X"), (1, ["no such book"]))
        code, lines = run_cli("rename-book", "1")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["title and author are needed"])
        self.assertEqual(self.titles(), ["Dune", "Emma"])

    def test_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("remove-book:") for line in lines))
        self.assertTrue(any(line.strip().startswith("rename-book:") for line in lines))


if __name__ == "__main__":
    unittest.main()
