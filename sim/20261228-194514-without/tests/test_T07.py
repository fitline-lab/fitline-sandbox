import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book["id"]


def update(body):
    return server.dispatch("POST", "/books/update", body)


def remove(body):
    return server.dispatch("POST", "/books/remove", body)


def listed_ids(path="/books"):
    _, data = server.dispatch("GET", path, None)
    return [b["id"] for b in data]


class TestUpdate(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_update_changes_the_given_fields_and_answers_the_book(self):
        dune = add_book()
        status, book = update({"id": dune, "title": "Dune Messiah", "tags": ["SF"]})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], dune)
        self.assertEqual(book["title"], "Dune Messiah")
        self.assertEqual(book["author"], "Herbert")
        self.assertEqual(book["tags"], ["sf"])
        _, data = server.dispatch("GET", "/books", None)
        self.assertEqual(data[0]["title"], "Dune Messiah")

    def test_update_author_only(self):
        dune = add_book()
        status, book = update({"id": dune, "author": "Frank Herbert"})
        self.assertEqual(status, 200)
        self.assertEqual(book["author"], "Frank Herbert")
        self.assertEqual(book["title"], "Dune")

    def test_unknown_id_is_404(self):
        add_book()
        self.assertEqual(update({"id": 99, "title": "X"}),
                         (404, {"error": "no such book"}))
        self.assertEqual(update({"title": "X"}), (404, {"error": "no such book"}))

    def test_nothing_to_change_is_400(self):
        dune = add_book()
        self.assertEqual(update({"id": dune}), (400, {"error": "nothing to change"}))
        self.assertEqual(update({"id": dune, "isbn": "x"}),
                         (400, {"error": "nothing to change"}))

    def test_empty_title_or_author_is_400_and_nothing_changes(self):
        dune = add_book()
        self.assertEqual(update({"id": dune, "title": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(update({"id": dune, "author": "", "title": "New"}),
                         (400, {"error": "title and author are needed"}))
        _, data = server.dispatch("GET", "/books", None)
        self.assertEqual((data[0]["title"], data[0]["author"]), ("Dune", "Herbert"))

    def test_too_long_title_is_400_and_nothing_changes(self):
        dune = add_book()
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(update({"id": dune, "title": long_title, "tags": ["a"]}),
                         (400, {"error": "the title is too long"}))
        _, data = server.dispatch("GET", "/books", None)
        self.assertEqual(data[0]["title"], "Dune")
        self.assertEqual(data[0]["tags"], [])

    def test_bad_tags_are_400_and_nothing_changes(self):
        dune = add_book()
        status, data = update({"id": dune, "title": "New", "tags": ["two words"]})
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "tags must be a list of words"})
        _, books = server.dispatch("GET", "/books", None)
        self.assertEqual(books[0]["title"], "Dune")


class TestRemove(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_answers_the_book_and_takes_it_off_the_lists(self):
        dune = add_book()
        emma = add_book("Emma", "Austen")
        status, book = remove({"id": dune})
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], dune)
        self.assertEqual(book["title"], "Dune")
        self.assertEqual(listed_ids(), [emma])
        self.assertEqual(listed_ids("/books/removed"), [dune])
        self.assertEqual(server.dispatch("GET", "/isbn?isbn=1", None)[0], 404)

    def test_removed_book_cannot_be_removed_or_changed_again(self):
        dune = add_book()
        remove({"id": dune})
        self.assertEqual(remove({"id": dune}), (404, {"error": "no such book"}))
        self.assertEqual(update({"id": dune, "title": "X"}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/books/rate",
                                         {"id": dune, "stars": 3})[0], 404)

    def test_unknown_id_is_404(self):
        self.assertEqual(remove({"id": 5}), (404, {"error": "no such book"}))
        self.assertEqual(remove({}), (404, {"error": "no such book"}))

    def test_a_lent_book_stays(self):
        dune = add_book()
        member = server.dispatch("POST", "/members", {"name": "Ann"})[1]["id"]
        server.dispatch("POST", "/loans", {"book_id": dune, "member_id": member})
        self.assertEqual(remove({"id": dune}), (409, {"error": "the book is out"}))
        self.assertEqual(listed_ids(), [dune])
        self.assertEqual(listed_ids("/books/removed"), [])

    def test_removed_books_list_latest_first_and_keep_only_some(self):
        ids = [add_book("Book %d" % n) for n in range(config.KEEP_REMOVED + 2)]
        for book_id in ids:
            remove({"id": book_id})
        removed = listed_ids("/books/removed")
        self.assertEqual(len(removed), config.KEEP_REMOVED)
        self.assertEqual(removed, list(reversed(ids))[:config.KEEP_REMOVED])

    def test_keep_removed_is_read_when_used(self):
        ids = [add_book("Book %d" % n) for n in range(4)]
        with mock.patch.object(config, "KEEP_REMOVED", 2):
            for book_id in ids:
                remove({"id": book_id})
        self.assertEqual(listed_ids("/books/removed"), [ids[3], ids[2]])


class TestIdsAreNeverReused(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_book_gets_a_new_id_after_a_removal(self):
        first = add_book()
        second = add_book()
        remove({"id": second})
        third = add_book("Emma", "Austen")
        self.assertEqual(third, second + 1)
        self.assertNotEqual(third, first)

    def test_ids_stay_new_after_the_latest_book_is_removed_many_times(self):
        seen = set()
        for n in range(config.KEEP_REMOVED + 3):
            book_id = add_book("Book %d" % n)
            self.assertNotIn(book_id, seen)
            seen.add(book_id)
            remove({"id": book_id})
        self.assertNotIn(add_book("Last"), seen)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_book_prints_and_removes(self):
        dune = add_book()
        self.assertEqual(run_cli("remove-book", str(dune)),
                         (0, ["removed book %d" % dune]))
        self.assertEqual(listed_ids(), [])

    def test_remove_book_unknown_or_removed_is_1(self):
        code, lines = run_cli("remove-book", "42")
        self.assertEqual((code, lines), (1, ["no such book"]))
        dune = add_book()
        run_cli("remove-book", str(dune))
        code, lines = run_cli("remove-book", str(dune))
        self.assertEqual((code, lines), (1, ["no such book"]))

    def test_remove_book_lent_is_1_and_the_book_stays(self):
        dune = add_book()
        member = server.dispatch("POST", "/members", {"name": "Ann"})[1]["id"]
        server.dispatch("POST", "/loans", {"book_id": dune, "member_id": member})
        code, lines = run_cli("remove-book", str(dune))
        self.assertEqual((code, lines), (1, ["the book is out"]))
        self.assertEqual(listed_ids(), [dune])

    def test_rename_book_joins_the_title_words(self):
        dune = add_book()
        self.assertEqual(run_cli("rename-book", str(dune), "Dune", "Messiah"),
                         (0, ["renamed book %d" % dune]))
        _, data = server.dispatch("GET", "/books", None)
        self.assertEqual(data[0]["title"], "Dune Messiah")

    def test_rename_book_errors_return_1(self):
        dune = add_book()
        self.assertEqual(run_cli("rename-book", "42", "X"), (1, ["no such book"]))
        code, lines = run_cli("rename-book", str(dune))
        self.assertEqual((code, lines), (1, ["title and author are needed"]))
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        code, lines = run_cli("rename-book", str(dune), long_title)
        self.assertEqual((code, lines), (1, ["the title is too long"]))

    def test_new_commands_have_help_text(self):
        for name in ("remove-book", "rename-book"):
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
