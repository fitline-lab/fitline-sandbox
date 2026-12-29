import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def book(title="Dune", author="Herbert", tags=None):
    body = {"title": title, "author": author}
    if tags is not None:
        body["tags"] = tags
    return server.dispatch("POST", "/books", body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestChangeAndRemoveAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_update_changes_title_author_and_tags(self):
        _, made = book(tags=["sf"])
        status, data = server.dispatch("POST", "/books/update", {
            "id": made["id"], "title": "Children of Dune", "author": "F. Herbert", "tags": ["Classic"],
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], made["id"])
        self.assertEqual(data["title"], "Children of Dune")
        self.assertEqual(data["author"], "F. Herbert")
        self.assertEqual(data["tags"], ["classic"])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Children of Dune")

    def test_update_leaves_the_fields_not_given(self):
        _, made = book(tags=["sf"])
        status, data = server.dispatch("POST", "/books/update", {"id": made["id"], "title": "Emperor"})
        self.assertEqual(status, 200)
        self.assertEqual(data["title"], "Emperor")
        self.assertEqual(data["author"], "Herbert")
        self.assertEqual(data["tags"], ["sf"])

    def test_update_with_no_field_is_refused(self):
        _, made = book()
        status, data = server.dispatch("POST", "/books/update", {"id": made["id"]})
        self.assertEqual((status, data["error"]), (400, "nothing to change"))

    def test_update_of_unknown_book_is_404(self):
        book()
        status, data = server.dispatch("POST", "/books/update", {"id": 99, "title": "X"})
        self.assertEqual((status, data), (404, {"error": "no such book"}))
        status, data = server.dispatch("POST", "/books/update", {"title": "X"})
        self.assertEqual((status, data), (404, {"error": "no such book"}))

    def test_update_with_bad_values_is_400_and_changes_nothing(self):
        _, made = book(tags=["sf"])
        cases = [
            ({"title": ""}, "title and author are needed"),
            ({"author": ""}, "title and author are needed"),
            ({"title": "x" * (config.MAX_TITLE_LENGTH + 1)}, "the title is too long"),
            ({"title": "New", "tags": ["two words"]}, "tags must be a list of words"),
        ]
        for body, message in cases:
            with self.subTest(body=body):
                status, data = server.dispatch("POST", "/books/update", dict(body, id=made["id"]))
                self.assertEqual((status, data), (400, {"error": message}))
                self.assertEqual(models.find_book(made["id"]).title, "Dune")
                self.assertEqual(models.find_book(made["id"]).tags, ["sf"])

    def test_remove_takes_the_book_off_the_shelf(self):
        _, first = book("A", "X")
        _, second = book("B", "Y")
        status, data = server.dispatch("POST", "/books/remove", {"id": first["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], first["id"])
        self.assertEqual(data["title"], "A")
        ids = [b["id"] for b in server.dispatch("GET", "/books")[1]]
        self.assertEqual(ids, [second["id"]])
        self.assertEqual([b["id"] for b in server.dispatch("GET", "/books/damaged")[1]], [])
        self.assertNotIn(first["id"], [b.id for b in models.BOOKS])

    def test_removing_twice_or_an_unknown_book_is_404(self):
        _, made = book()
        server.dispatch("POST", "/books/remove", {"id": made["id"]})
        for body in ({"id": made["id"]}, {"id": 99}, {}):
            with self.subTest(body=body):
                status, data = server.dispatch("POST", "/books/remove", body)
                self.assertEqual((status, data), (404, {"error": "no such book"}))

    def test_a_lent_book_is_not_removed(self):
        _, made = book()
        _, member = server.dispatch("POST", "/members", {"name": "Ann"})
        server.dispatch("POST", "/loans", {"book_id": made["id"], "member_id": member["id"]})
        status, data = server.dispatch("POST", "/books/remove", {"id": made["id"]})
        self.assertEqual((status, data), (409, {"error": "the book is out"}))
        self.assertIsNotNone(models.find_book(made["id"]))

    def test_ids_are_never_given_to_a_second_book(self):
        _, first = book("A", "X")
        book("B", "Y")
        server.dispatch("POST", "/books/remove", {"id": first["id"]})
        _, third = book("C", "Z")
        self.assertEqual(third["id"], 3)
        self.assertEqual(len({b.id for b in models.BOOKS}), len(models.BOOKS))

    def test_removed_books_are_listed_latest_first(self):
        _, a = book("A", "X")
        _, b = book("B", "Y")
        server.dispatch("POST", "/books/remove", {"id": a["id"]})
        server.dispatch("POST", "/books/remove", {"id": b["id"]})
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([x["title"] for x in data], ["B", "A"])

    def test_only_the_latest_removed_books_are_kept(self):
        ids = [book("T%d" % n, "X")[1]["id"] for n in range(12)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        data = server.dispatch("GET", "/books/removed")[1]
        self.assertEqual(len(data), config.KEEP_REMOVED)
        self.assertEqual([x["id"] for x in data], list(reversed(ids))[:config.KEEP_REMOVED])

    def test_keep_removed_is_read_when_used(self):
        ids = [book("T%d" % n, "X")[1]["id"] for n in range(3)]
        with mock.patch.object(config, "KEEP_REMOVED", 2):
            for book_id in ids:
                server.dispatch("POST", "/books/remove", {"id": book_id})
            self.assertEqual(len(server.dispatch("GET", "/books/removed")[1]), 2)


class TestChangeAndRemoveCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_book_command(self):
        book("Dune", "Herbert")
        self.assertEqual(run("remove-book", "1"), (0, ["removed book 1"]))
        self.assertEqual(models.BOOKS, [])

    def test_remove_book_command_refusals(self):
        self.assertEqual(run("remove-book", "7"), (1, ["no such book"]))
        self.assertEqual(run("remove-book", "x"), (1, ["no such book"]))
        self.assertEqual(run("remove-book"), (1, ["no such book"]))
        book()
        server.dispatch("POST", "/members", {"name": "Ann"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 1})
        self.assertEqual(run("remove-book", "1"), (1, ["the book is out"]))
        self.assertIsNotNone(models.find_book(1))

    def test_rename_book_command_joins_the_title_words(self):
        book("Dune", "Herbert")
        self.assertEqual(run("rename-book", "1", "Children", "of", "Dune"), (0, ["renamed book 1"]))
        self.assertEqual(models.find_book(1).title, "Children of Dune")

    def test_rename_book_command_refusals(self):
        self.assertEqual(run("rename-book", "5", "X"), (1, ["no such book"]))
        book()
        code, lines = run("rename-book", "1")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["title and author are needed"])
        self.assertEqual(models.find_book(1).title, "Dune")

    def test_new_commands_have_help_text(self):
        for name in ("remove-book", "rename-book"):
            with self.subTest(name=name):
                function, text = cli.COMMANDS[name]
                self.assertTrue(text)
                self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
