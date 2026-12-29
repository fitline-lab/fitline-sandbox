import io
import unittest

from shelf import cli, config, models, server


def run_cli(*args):
    out = io.StringIO()
    code = cli.main(list(args), out)
    return code, out.getvalue().splitlines()


class TestChangeAndRemoveBooks(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_keep = config.KEEP_REMOVED

    def tearDown(self):
        config.KEEP_REMOVED = self.old_keep

    def add_book(self, title="Dune", author="Herbert"):
        return server.dispatch("POST", "/books", {"title": title, "author": author})[1]

    def ids_listed(self):
        return [b["id"] for b in server.dispatch("GET", "/books")[1]]

    # Update

    def test_update_changes_given_parts_only(self):
        book = self.add_book()
        status, data = server.dispatch("POST", "/books/update", {
            "id": book["id"], "author": "Frank Herbert", "tags": ["SF", "sf"]
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(data["author"], "Frank Herbert")
        self.assertEqual(data["tags"], ["sf"])
        listed = server.dispatch("GET", "/books")[1][0]
        self.assertEqual(listed["author"], "Frank Herbert")

    def test_update_unknown_book(self):
        self.assertEqual(server.dispatch("POST", "/books/update", {
            "id": 9, "title": "X"
        })[0:2], (404, {"error": "no such book"}))

    def test_update_needs_something_to_change(self):
        book = self.add_book()
        self.assertEqual(server.dispatch("POST", "/books/update", {"id": book["id"]}),
                         (400, {"error": "nothing to change"}))

    def test_update_bad_parts_change_nothing(self):
        book = self.add_book()
        for body, message in [
            ({"title": ""}, "title and author are needed"),
            ({"author": ""}, "title and author are needed"),
            ({"title": "x" * (config.MAX_TITLE_LENGTH + 1)}, "the title is too long"),
            ({"title": "New", "tags": "sf"}, "tags must be a list of words"),
        ]:
            body["id"] = book["id"]
            self.assertEqual(server.dispatch("POST", "/books/update", body),
                             (400, {"error": message}))
        listed = server.dispatch("GET", "/books")[1][0]
        self.assertEqual((listed["title"], listed["author"]), ("Dune", "Herbert"))

    def test_update_title_length_is_configurable(self):
        book = self.add_book()
        config.MAX_TITLE_LENGTH = 3
        try:
            status, data = server.dispatch("POST", "/books/update", {
                "id": book["id"], "title": "abcd"
            })
        finally:
            config.MAX_TITLE_LENGTH = 200
        self.assertEqual((status, data), (400, {"error": "the title is too long"}))

    # Remove

    def test_remove_takes_book_from_lists(self):
        book = self.add_book()
        other = self.add_book("Emma", "Austen")
        status, data = server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(self.ids_listed(), [other["id"]])
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (404, {"error": "no such book"}))

    def test_remove_unknown_book(self):
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": 5}),
                         (404, {"error": "no such book"}))

    def test_lent_book_cannot_be_removed(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(server.dispatch("POST", "/books/remove", {"id": book["id"]}),
                         (409, {"error": "the book is out"}))
        self.assertEqual(self.ids_listed(), [book["id"]])
        self.assertEqual(len(models.LOANS), 1)

    def test_removed_reference_book_leaves_reference_list(self):
        book = self.add_book()
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(models.REFERENCE_BOOKS, [])

    # Ids are never reused

    def test_ids_are_not_given_again_after_removal(self):
        first = self.add_book()
        server.dispatch("POST", "/books/remove", {"id": first["id"]})
        second = self.add_book("Emma", "Austen")
        self.assertEqual(second["id"], first["id"] + 1)

    def test_ids_are_not_given_again_after_the_last_book_is_removed(self):
        ids = []
        for n in range(config.KEEP_REMOVED + 3):
            book = self.add_book("Book %d" % n)
            ids.append(book["id"])
            server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(self.add_book()["id"], max(ids) + 1)

    # Removed books

    def test_removed_books_latest_first(self):
        a = self.add_book("A")
        b = self.add_book("B")
        server.dispatch("POST", "/books/remove", {"id": a["id"]})
        server.dispatch("POST", "/books/remove", {"id": b["id"]})
        status, data = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([x["title"] for x in data], ["B", "A"])
        self.assertEqual(data[0]["id"], b["id"])

    def test_only_keep_removed_are_kept(self):
        config.KEEP_REMOVED = 2
        for n in range(4):
            book = self.add_book("Book %d" % n)
            server.dispatch("POST", "/books/remove", {"id": book["id"]})
        titles = [x["title"] for x in server.dispatch("GET", "/books/removed")[1]]
        self.assertEqual(titles, ["Book 3", "Book 2"])

    def test_default_keep_removed_is_ten(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        for n in range(12):
            book = self.add_book("Book %d" % n)
            server.dispatch("POST", "/books/remove", {"id": book["id"]})
        self.assertEqual(len(server.dispatch("GET", "/books/removed")[1]), 10)

    # Command line

    def test_remove_book_command(self):
        book = self.add_book()
        self.assertEqual(run_cli("remove-book", str(book["id"])), (0, ["removed book %d" % book["id"]]))
        self.assertEqual(run_cli("remove-book", str(book["id"])), (1, ["no such book"]))

    def test_remove_book_command_lent_book(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(run_cli("remove-book", str(book["id"])), (1, ["the book is out"]))

    def test_rename_book_command(self):
        book = self.add_book()
        code, lines = run_cli("rename-book", str(book["id"]), "Children", "of", "Dune")
        self.assertEqual((code, lines), (0, ["renamed book %d" % book["id"]]))
        self.assertEqual(models.find_book(book["id"]).title, "Children of Dune")

    def test_rename_book_command_errors(self):
        book = self.add_book()
        self.assertEqual(run_cli("rename-book", "99", "X"), (1, ["no such book"]))
        self.assertEqual(run_cli("rename-book", str(book["id"])),
                         (1, ["title and author are needed"]))
        self.assertEqual(models.find_book(book["id"]).title, "Dune")

    def test_commands_have_help(self):
        for name in ("remove-book", "rename-book"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
