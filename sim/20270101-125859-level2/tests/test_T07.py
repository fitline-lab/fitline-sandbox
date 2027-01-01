import io
import unittest

from shelf import cli, config, models, server


def add_book(title, author="Someone"):
    status, data = server.dispatch("POST", "/books", {"title": title, "author": author})
    assert status == 201, data
    return data["id"]


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def lend(book_id):
    _, member = server.dispatch("POST", "/members", {"name": "Ada"})
    status, _ = server.dispatch(
        "POST", "/loans", {"book_id": book_id, "member_id": member["id"]})
    assert status == 201


class TestUpdateBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")

    def update(self, **body):
        return server.dispatch("POST", "/books/update", dict(id=self.dune, **body))

    def stored(self):
        return server.dispatch("GET", "/books")[1][0]

    def test_changes_title_and_keeps_author(self):
        status, book = self.update(title="Dune Messiah")
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], self.dune)
        self.assertEqual(book["title"], "Dune Messiah")
        self.assertEqual(book["author"], "Herbert")
        self.assertEqual(self.stored()["title"], "Dune Messiah")

    def test_changes_author(self):
        status, book = self.update(author="Frank Herbert")
        self.assertEqual(status, 200)
        self.assertEqual(book["author"], "Frank Herbert")

    def test_changes_tags(self):
        status, book = self.update(tags=["Sci-Fi", "classic"])
        self.assertEqual(status, 200)
        self.assertEqual(book["tags"], ["sci-fi", "classic"])

    def test_unknown_id_is_404(self):
        status, data = server.dispatch("POST", "/books/update", {"id": 999, "title": "X"})
        self.assertEqual((status, data["error"]), (404, "no such book"))

    def test_nothing_to_change_is_400(self):
        status, data = server.dispatch("POST", "/books/update", {"id": self.dune})
        self.assertEqual((status, data["error"]), (400, "nothing to change"))

    def test_empty_title_or_author_is_400_and_changes_nothing(self):
        for body in ({"title": ""}, {"author": ""}, {"title": "", "author": "X"}):
            status, data = self.update(**body)
            self.assertEqual((status, data["error"]), (400, "title and author are needed"))
        self.assertEqual(self.stored()["title"], "Dune")
        self.assertEqual(self.stored()["author"], "Herbert")

    def test_too_long_title_is_400_and_changes_nothing(self):
        status, data = self.update(title="x" * (config.MAX_TITLE_LENGTH + 1))
        self.assertEqual((status, data["error"]), (400, "the title is too long"))
        self.assertEqual(self.stored()["title"], "Dune")

    def test_bad_tags_change_nothing_else(self):
        status, data = self.update(title="Changed", tags=["two words"])
        self.assertEqual(status, 400)
        self.assertEqual(self.stored()["title"], "Dune")


class TestRemoveBook(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("Emma", "Austen")

    def remove(self, book_id):
        return server.dispatch("POST", "/books/remove", {"id": book_id})

    def test_removes_book_and_returns_it(self):
        status, book = self.remove(self.dune)
        self.assertEqual(status, 200)
        self.assertEqual((book["id"], book["title"]), (self.dune, "Dune"))
        _, books = server.dispatch("GET", "/books")
        self.assertEqual([b["id"] for b in books], [self.emma])

    def test_removed_book_is_gone_from_other_lists(self):
        self.remove(self.dune)
        _, authors = server.dispatch("GET", "/authors")
        self.assertNotIn("Herbert", [a["author"] for a in authors])
        _, tags = server.dispatch("GET", "/tags")
        self.assertEqual(tags, [])

    def test_unknown_or_already_removed_is_404(self):
        self.assertEqual(self.remove(999), (404, {"error": "no such book"}))
        self.remove(self.dune)
        self.assertEqual(self.remove(self.dune), (404, {"error": "no such book"}))

    def test_lent_book_is_409_and_stays(self):
        lend(self.dune)
        self.assertEqual(self.remove(self.dune), (409, {"error": "the book is out"}))
        _, books = server.dispatch("GET", "/books")
        self.assertIn(self.dune, [b["id"] for b in books])

    def test_ids_are_never_given_again(self):
        self.remove(self.emma)
        new = add_book("Hamlet", "Shakespeare")
        self.assertGreater(new, self.emma)
        self.assertNotIn(new, (self.dune, self.emma))
        self.remove(new)
        self.assertNotEqual(add_book("Ulysses", "Joyce"), new)

    def test_removed_list_latest_first(self):
        self.remove(self.dune)
        self.remove(self.emma)
        status, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in removed], ["Emma", "Dune"])

    def test_only_keep_removed_are_kept(self):
        original = config.KEEP_REMOVED
        self.addCleanup(setattr, config, "KEEP_REMOVED", original)
        config.KEEP_REMOVED = 2
        ids = [add_book("Book %d" % n) for n in range(4)]
        for book_id in ids:
            self.remove(book_id)
        _, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual([b["title"] for b in removed], ["Book 3", "Book 2"])

    def test_default_keep_removed_is_ten(self):
        self.assertEqual(config.KEEP_REMOVED, 10)
        for n in range(12):
            self.remove(add_book("Extra %d" % n))
        _, removed = server.dispatch("GET", "/books/removed")
        self.assertEqual(len(removed), 10)
        self.assertEqual(removed[0]["title"], "Extra 11")


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")

    def test_remove_book(self):
        self.assertEqual(run("remove-book", str(self.dune)),
                         (0, ["removed book %d" % self.dune]))
        self.assertEqual(run("remove-book", str(self.dune)), (1, ["no such book"]))

    def test_remove_lent_book(self):
        lend(self.dune)
        self.assertEqual(run("remove-book", str(self.dune)), (1, ["the book is out"]))

    def test_rename_book_joins_words(self):
        self.assertEqual(run("rename-book", str(self.dune), "Dune", "Messiah"),
                         (0, ["renamed book %d" % self.dune]))
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune Messiah")

    def test_rename_unknown_book(self):
        self.assertEqual(run("rename-book", "999", "X"), (1, ["no such book"]))

    def test_rename_with_empty_title(self):
        self.assertEqual(run("rename-book", str(self.dune)),
                         (1, ["title and author are needed"]))
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["title"], "Dune")

    def test_commands_have_help_text(self):
        for name in ("remove-book", "rename-book"):
            function, text = cli.COMMANDS[name]
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
