"""Change and remove books."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


class BookTest(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.ada = server.dispatch("POST", "/members", {"name": "Ada"})

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def update(self, body):
        return server.dispatch("POST", "/books/update", body)

    def remove(self, book_id):
        return server.dispatch("POST", "/books/remove", {"id": book_id})

    def ids_in_library(self):
        _, books = server.dispatch("GET", "/books")
        return [b["id"] for b in books]


class TestUpdateBook(BookTest):
    def test_change_the_title_and_author(self):
        status, data = self.update({"id": self.dune["id"], "title": "Dune Messiah", "author": "F. Herbert"})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.dune["id"])
        self.assertEqual(data["title"], "Dune Messiah")
        self.assertEqual(data["author"], "F. Herbert")
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["title"], "Dune Messiah")

    def test_change_only_the_title_keeps_the_author(self):
        status, data = self.update({"id": self.dune["id"], "title": "Dune II"})
        self.assertEqual(status, 200)
        self.assertEqual((data["title"], data["author"]), ("Dune II", "Herbert"))

    def test_change_the_tags(self):
        status, data = self.update({"id": self.dune["id"], "tags": ["SciFi", "classic"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["tags"], ["scifi", "classic"])
        self.assertEqual(data["title"], "Dune")
        _, data = self.update({"id": self.dune["id"], "tags": []})
        self.assertEqual(data["tags"], [])

    def test_nothing_to_change_is_400(self):
        for body in [{"id": self.dune["id"]}, {"id": self.dune["id"], "isbn": "1234567890"}]:
            status, data = self.update(body)
            self.assertEqual(status, 400)
            self.assertEqual(data["error"], "nothing to change")

    def test_an_unknown_book_is_404(self):
        status, data = self.update({"id": 99, "title": "X"})
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "no such book")

    def test_a_missing_id_is_404(self):
        status, data = self.update({"title": "X"})
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "no such book")

    def test_an_empty_title_or_author_is_400(self):
        for body in [{"title": ""}, {"author": ""}, {"title": None}, {"title": 5}]:
            body["id"] = self.dune["id"]
            status, data = self.update(body)
            self.assertEqual(status, 400, body)
            self.assertEqual(data["error"], "title and author are needed", body)

    def test_a_long_title_is_400(self):
        status, data = self.update({"id": self.dune["id"], "title": "x" * (config.MAX_TITLE_LENGTH + 1)})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "the title is too long")

    def test_a_bad_tag_is_400_and_nothing_changes(self):
        status, data = self.update({"id": self.dune["id"], "title": "New", "tags": ["two words"]})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "tags must be a list of words")
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune")

    def test_a_bad_title_with_a_good_tag_changes_nothing(self):
        status, _ = self.update({"id": self.dune["id"], "title": "", "tags": ["fine"]})
        self.assertEqual(status, 400)
        book = models.find_book(self.dune["id"])
        self.assertEqual((book.title, book.tags), ("Dune", []))

    def test_the_changed_book_keeps_its_loan(self):
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
        status, data = self.update({"id": self.dune["id"], "title": "Dune 2"})
        self.assertEqual(status, 200)
        self.assertFalse(data["available"])


class TestRemoveBook(BookTest):
    def test_remove_returns_the_book_and_it_leaves_the_library(self):
        status, data = self.remove(self.dune["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.dune["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(self.ids_in_library(), [self.emma["id"]])
        status, _ = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)

    def test_a_removed_book_is_gone_from_the_searches_and_the_authors(self):
        self.remove(self.dune["id"])
        _, found = server.dispatch("GET", "/books?q=Dune")
        self.assertEqual(found, [])
        _, authors = server.dispatch("GET", "/authors")
        self.assertEqual([a["author"] for a in authors], ["Austen"])
        _, isbn = server.dispatch("GET", "/isbn?isbn=0000000000")
        self.assertEqual(isbn["error"], "no such book")

    def test_an_unknown_or_removed_book_is_404(self):
        self.assertEqual(self.remove(99), (404, {"error": "no such book"}))
        self.remove(self.dune["id"])
        self.assertEqual(self.remove(self.dune["id"]), (404, {"error": "no such book"}))
        self.assertEqual(self.remove(None), (404, {"error": "no such book"}))

    def test_a_lent_book_stays(self):
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
        self.assertEqual(self.remove(self.dune["id"]), (409, {"error": "the book is out"}))
        self.assertEqual(self.ids_in_library(), [self.dune["id"], self.emma["id"]])
        _, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(removed, [])

    def test_a_removed_book_cannot_be_lent_or_changed(self):
        self.remove(self.dune["id"])
        status, data = server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
        self.assertEqual((status, data["error"]), (404, "no such book"))
        status, _ = self.update({"id": self.dune["id"], "title": "X"})
        self.assertEqual(status, 404)

    def test_a_removed_book_leaves_its_reference_list(self):
        server.dispatch("POST", "/books/reference", {"id": self.dune["id"]})
        self.remove(self.dune["id"])
        self.assertEqual(models.REFERENCE_BOOKS, [])

    def test_a_removed_book_ends_its_holds(self):
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
        _, bob = server.dispatch("POST", "/members", {"name": "Bob"})
        server.dispatch("POST", "/holds", {"book_id": self.dune["id"], "member_id": bob["id"]})
        models.give_back(self.dune["id"])
        self.remove(self.dune["id"])
        self.assertEqual(models.HOLDS, [])

    def test_the_stats_do_not_list_a_removed_book(self):
        for _ in range(2):
            server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
            server.dispatch("POST", "/returns", {"book_id": self.dune["id"]})
        server.dispatch("POST", "/loans", {"book_id": self.emma["id"], "member_id": self.ada["id"]})
        self.remove(self.dune["id"])
        status, data = server.dispatch("GET", "/stats")
        self.assertEqual(status, 200)
        self.assertEqual([p["book_id"] for p in data["popular"]], [self.emma["id"]])


class TestIdsAreNeverReused(BookTest):
    def test_a_new_book_after_a_removal_gets_a_new_id(self):
        self.remove(self.emma["id"])
        _, new = server.dispatch("POST", "/books", {"title": "Ivanhoe", "author": "Scott"})
        self.assertEqual(new["id"], 3)

    def test_removing_the_latest_book_does_not_reuse_its_id(self):
        self.remove(self.emma["id"])
        self.remove(self.dune["id"])
        _, new = server.dispatch("POST", "/books", {"title": "Ivanhoe", "author": "Scott"})
        self.assertEqual(new["id"], 3)

    def test_ids_still_start_at_1_after_a_reset(self):
        models.reset()
        _, new = server.dispatch("POST", "/books", {"title": "Ivanhoe", "author": "Scott"})
        self.assertEqual(new["id"], 1)


class TestRemovedBooks(BookTest):
    def test_the_removed_books_latest_first(self):
        self.remove(self.dune["id"])
        self.remove(self.emma["id"])
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [self.emma["id"], self.dune["id"]])
        self.assertEqual(data[0]["title"], "Emma")

    def test_only_the_latest_keep_removed_are_kept(self):
        with mock.patch.object(config, "KEEP_REMOVED", 2):
            ids = []
            for n in range(3):
                _, book = server.dispatch("POST", "/books", {"title": "B%d" % n, "author": "A"})
                ids.append(book["id"])
                self.remove(book["id"])
            _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual([b["id"] for b in data], [ids[2], ids[1]])

    def test_the_default_keep_removed_is_10(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        for n in range(12):
            _, book = server.dispatch("POST", "/books", {"title": "B%d" % n, "author": "A"})
            self.remove(book["id"])
        _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(data), 10)

    def test_no_removed_books_is_an_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/books/removed"), (200, []))


class TestCommands(BookTest):
    def test_remove_book_prints_the_removal(self):
        code, lines = self.run_cli("remove-book", str(self.dune["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["removed book %d" % self.dune["id"]])

    def test_remove_book_of_an_unknown_book(self):
        code, lines = self.run_cli("remove-book", "99")
        self.assertEqual((code, lines), (1, ["no such book"]))
        code, lines = self.run_cli("remove-book", "x")
        self.assertEqual((code, lines), (1, ["no such book"]))
        code, lines = self.run_cli("remove-book")
        self.assertEqual((code, lines), (1, ["no such book"]))

    def test_remove_book_of_a_lent_book(self):
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": self.ada["id"]})
        code, lines = self.run_cli("remove-book", str(self.dune["id"]))
        self.assertEqual((code, lines), (1, ["the book is out"]))

    def test_rename_book_joins_the_title_words(self):
        code, lines = self.run_cli("rename-book", str(self.dune["id"]), "Dune", "Messiah")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["renamed book %d" % self.dune["id"]])
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune Messiah")

    def test_rename_book_of_an_unknown_book(self):
        code, lines = self.run_cli("rename-book", "99", "X")
        self.assertEqual((code, lines), (1, ["no such book"]))

    def test_rename_book_with_no_title(self):
        code, lines = self.run_cli("rename-book", str(self.dune["id"]))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["title and author are needed"])
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune")

    def test_the_new_commands_have_help_texts(self):
        for name in ("remove-book", "rename-book"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)
        self.assertIn("ID", cli.COMMANDS["remove-book"][1])
        self.assertIn("TITLE", cli.COMMANDS["rename-book"][1])


if __name__ == "__main__":
    unittest.main()
