"""Change and remove books: POST /books/update, POST /books/remove, GET /books/removed, and the commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author="Someone"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def update(body):
    return server.dispatch("POST", "/books/update", body)


def remove(book_id):
    return server.dispatch("POST", "/books/remove", {"id": book_id})


def titles(target="/books"):
    _, data = server.dispatch("GET", target)
    return [b["title"] for b in data]


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestUpdateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")

    def test_a_change_answers_the_book(self):
        status, data = update({"id": self.dune["id"], "title": "Dune Messiah"})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.dune["id"])
        self.assertEqual(data["title"], "Dune Messiah")
        self.assertEqual(data["author"], "Herbert")
        self.assertEqual(titles(), ["Dune Messiah"])

    def test_author_and_tags_can_change_too(self):
        status, data = update({"id": self.dune["id"], "author": "F. Herbert", "tags": ["SciFi", "classic"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["author"], "F. Herbert")
        self.assertEqual(data["tags"], ["scifi", "classic"])
        self.assertEqual(data["title"], "Dune")

    def test_unknown_book_is_404(self):
        self.assertEqual(update({"id": 99, "title": "X"}), (404, {"error": "no such book"}))

    def test_no_field_to_change_is_400(self):
        self.assertEqual(update({"id": self.dune["id"]}), (400, {"error": "nothing to change"}))

    def test_empty_title_or_author_is_400_and_nothing_changes(self):
        message = {"error": "title and author are needed"}
        self.assertEqual(update({"id": self.dune["id"], "title": ""}), (400, message))
        self.assertEqual(update({"id": self.dune["id"], "author": ""}), (400, message))
        self.assertEqual(titles(), ["Dune"])

    def test_title_too_long_is_400(self):
        too_long = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(
            update({"id": self.dune["id"], "title": too_long}),
            (400, {"error": "the title is too long"}),
        )
        self.assertEqual(titles(), ["Dune"])

    def test_bad_tags_is_400_and_the_title_is_not_changed_either(self):
        status, data = update({"id": self.dune["id"], "title": "Changed", "tags": "classic"})
        self.assertEqual((status, data), (400, {"error": "tags must be a list of words"}))
        self.assertEqual(titles(), ["Dune"])

    def test_too_many_tags_is_400(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(
            update({"id": self.dune["id"], "tags": tags}),
            (400, {"error": "too many tags"}),
        )


class TestRemoveRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.plain = add("Plain")

    def test_a_removed_book_is_answered_and_gone_from_the_list(self):
        status, data = remove(self.dune["id"])
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.dune["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(titles(), ["Plain"])
        self.assertEqual(titles("/books/top"), [])

    def test_removing_again_or_an_unknown_book_is_404(self):
        remove(self.dune["id"])
        self.assertEqual(remove(self.dune["id"]), (404, {"error": "no such book"}))
        self.assertEqual(remove(99), (404, {"error": "no such book"}))

    def test_a_lent_book_is_409_and_stays(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        self.assertEqual(remove(self.dune["id"]), (409, {"error": "the book is out"}))
        self.assertEqual(titles(), ["Dune", "Plain"])

    def test_an_id_is_never_given_to_a_second_book(self):
        remove(self.plain["id"])
        newer = add("Newer")
        self.assertEqual(newer["id"], 3)
        self.assertNotIn(self.plain["id"], [b["id"] for b in server.dispatch("GET", "/books")[1]])

    def test_removed_books_latest_first(self):
        remove(self.dune["id"])
        remove(self.plain["id"])
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Plain", "Dune"])

    def test_only_the_latest_keep_removed_are_kept(self):
        with mock.patch.object(config, "KEEP_REMOVED", 2):
            for i in range(3):
                remove(add("Book %d" % i)["id"])
            self.assertEqual(
                [b["title"] for b in server.dispatch("GET", "/books/removed")[1]],
                ["Book 2", "Book 1"],
            )

    def test_the_default_keeps_ten(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        for i in range(12):
            remove(add("Book %d" % i)["id"])
        _, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(data), 10)
        self.assertEqual(data[0]["title"], "Book 11")


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")

    def test_remove_book_prints_and_removes(self):
        self.assertEqual(run("remove-book", str(self.dune["id"])), (0, ["removed book %d" % self.dune["id"]]))
        self.assertEqual(models.BOOKS, [])

    def test_remove_book_failures(self):
        self.assertEqual(run("remove-book", "99"), (1, ["no such book"]))
        self.assertEqual(run("remove-book", "x"), (1, ["no such book"]))
        self.assertEqual(run("remove-book"), (1, ["no such book"]))

    def test_remove_book_of_a_lent_book(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        self.assertEqual(run("remove-book", str(self.dune["id"])), (1, ["the book is out"]))
        self.assertEqual(len(models.BOOKS), 1)

    def test_rename_book_joins_the_words(self):
        code, lines = run("rename-book", str(self.dune["id"]), "Dune", "Messiah")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["renamed book %d" % self.dune["id"]])
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune Messiah")

    def test_rename_book_failures(self):
        self.assertEqual(run("rename-book", "99", "X"), (1, ["no such book"]))
        self.assertEqual(run("rename-book", str(self.dune["id"])), (1, ["title and author are needed"]))
        self.assertEqual(models.find_book(self.dune["id"]).title, "Dune")

    def test_help_lists_the_new_commands(self):
        code, lines = run()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("remove-book", text)
        self.assertIn("rename-book", text)


if __name__ == "__main__":
    unittest.main()
