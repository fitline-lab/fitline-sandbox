import io
import unittest

from shelf import cli, config, models, server


def add(title="Dune", author="Herbert"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


class TestUpdateBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_change_title_author_and_tags(self):
        book = add()
        status, result = server.dispatch("POST", "/books/update", {
            "id": book["id"], "title": "Children of Dune", "author": "F. Herbert", "tags": ["SF"]})
        self.assertEqual(status, 200)
        self.assertEqual(result["id"], book["id"])
        self.assertEqual(result["title"], "Children of Dune")
        self.assertEqual(result["author"], "F. Herbert")
        self.assertEqual(result["tags"], ["sf"])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Children of Dune")

    def test_only_the_given_fields_change(self):
        book = add()
        status, result = server.dispatch("POST", "/books/update", {"id": book["id"], "author": "X"})
        self.assertEqual(status, 200)
        self.assertEqual(result["title"], "Dune")
        self.assertEqual(result["author"], "X")

    def test_unknown_id(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": 99, "title": "A"}),
                         (404, {"error": "no such book"}))

    def test_nothing_to_change(self):
        book = add()
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"]}),
                         (400, {"error": "nothing to change"}))

    def test_bad_values_change_nothing(self):
        book = add()
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"], "title": ""}),
                         (400, {"error": "title and author are needed"}))
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"], "author": ""}),
                         (400, {"error": "title and author are needed"}))
        long_title = "x" * (config.MAX_TITLE_LENGTH + 1)
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"], "title": long_title}),
                         (400, {"error": "the title is too long"}))
        # A good title with a bad tag: nothing at all is changed.
        status, _ = server.dispatch("POST", "/books/update", {
            "id": book["id"], "title": "New", "tags": "not a list"})
        self.assertEqual(status, 400)
        self.assertEqual(models.find_book(book["id"]).title, "Dune")

    def test_removed_book_cannot_be_updated(self):
        book = add()
        server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"], "title": "A"})[0], 404)


class TestRemoveBook(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_remove_takes_the_book_off_the_lists(self):
        book = add()
        add("Emma", "Austen")
        status, result = server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(result["id"], book["id"])
        ids = [b["id"] for b in server.dispatch("GET", "/books")[1]]
        self.assertNotIn(book["id"], ids)
        self.assertEqual(server.dispatch("GET", "/books/removed")[1][0]["id"], book["id"])

    def test_unknown_or_already_removed(self):
        book = add()
        server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (404, {"error": "no such book"}))
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 42}),
                         (404, {"error": "no such book"}))

    def test_lent_book_stays(self):
        book = add()
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": 1})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (409, {"error": "the book is out"}))
        self.assertIsNotNone(models.find_book(book["id"]))
        self.assertEqual(server.dispatch("GET", "/books/removed")[1], [])

    def test_ids_are_never_reused(self):
        first = add()
        server.dispatch("POST", "/books/remove", {"id": first["id"]})
        second = add("Emma", "Austen")
        self.assertGreater(second["id"], first["id"])

    def test_removed_list_latest_first_and_capped(self):
        ids = [add("Book %d" % i)["id"] for i in range(config.KEEP_REMOVED + 2)]
        for book_id in ids:
            server.dispatch("POST", "/books/remove", {"id": book_id})
        removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(removed[0], 200)
        self.assertEqual(len(removed[1]), config.KEEP_REMOVED)
        self.assertEqual(removed[1][0]["id"], ids[-1])
        self.assertNotIn(ids[0], [b["id"] for b in removed[1]])

    def test_cap_is_read_when_used(self):
        old = config.KEEP_REMOVED
        try:
            config.KEEP_REMOVED = 1
            for title in ("A", "B"):
                server.dispatch("POST", "/books/remove", {"id": add(title)["id"]})
            self.assertEqual(len(server.dispatch("GET", "/books/removed")[1]), 1)
        finally:
            config.KEEP_REMOVED = old


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *args):
        output = io.StringIO()
        code = cli.main(list(args), output)
        return code, output.getvalue()

    def test_remove_book(self):
        self.run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(self.run_cli("remove-book", "1"), (0, "removed book 1\n"))
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "no such book\n"))
        self.assertEqual(self.run_cli("remove-book", "x"), (1, "no such book\n"))

    def test_remove_lent_book(self):
        self.run_cli("add-book", "Dune", "Herbert")
        self.run_cli("add-member", "Ada")
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 1})
        self.assertEqual(self.run_cli("remove-book", "1"), (1, "the book is out\n"))

    def test_rename_book(self):
        self.run_cli("add-book", "Dune", "Herbert")
        self.assertEqual(self.run_cli("rename-book", "1", "Children", "of", "Dune"),
                         (0, "renamed book 1\n"))
        self.assertEqual(models.find_book(1).title, "Children of Dune")
        self.assertEqual(self.run_cli("rename-book", "9", "X"), (1, "no such book\n"))
        self.assertEqual(self.run_cli("rename-book", "1", "x" * (config.MAX_TITLE_LENGTH + 1)),
                         (1, "the title is too long\n"))
        self.assertEqual(models.find_book(1).title, "Children of Dune")

    def test_commands_have_help(self):
        for name in ("remove-book", "rename-book"):
            self.assertIn(name, cli.COMMANDS)
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
