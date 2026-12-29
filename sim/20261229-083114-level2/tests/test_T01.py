"""Book tags: the data, the routes and the command line."""

import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsData(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once(self):
        book = models.add_book("Dune", "Herbert", tags=["  SF ", "classic", "sf"])
        self.assertEqual(book.tags, ["sf", "classic"])

    def test_no_tags_means_no_tags(self):
        self.assertEqual(models.add_book("Dune", "Herbert").tags, [])

    def test_a_bad_tag_adds_no_book(self):
        for bad in ["", "   ", "two words", "x" * (config.MAX_TAG_LENGTH + 1), 5]:
            with self.subTest(tag=bad):
                with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
                    models.add_book("Dune", "Herbert", tags=[bad])
        self.assertEqual(models.BOOKS, [])

    def test_tags_must_be_a_list_of_strings(self):
        for bad in ["sf", {"sf": 1}, [["sf"]]]:
            with self.subTest(tags=bad):
                with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
                    models.add_book("Dune", "Herbert", tags=bad)
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_adds_no_book(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        with self.assertRaisesRegex(ValueError, "^too many tags$"):
            models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        self.assertEqual(len(models.add_book("Dune", "Herbert", tags=tags).tags), config.MAX_TAGS)

    def test_limits_are_read_when_used(self):
        old = config.MAX_TAGS
        config.MAX_TAGS = 1
        try:
            with self.assertRaisesRegex(ValueError, "^too many tags$"):
                models.add_book("Dune", "Herbert", tags=["a", "b"])
        finally:
            config.MAX_TAGS = old

    def test_books_store_is_in_stores(self):
        self.assertIn(models.BOOKS, models.STORES)

    def test_reset_empties_books(self):
        models.add_book("Dune", "Herbert", tags=["sf"])
        models.reset()
        self.assertEqual(models.BOOKS, [])

    def test_tag_counts_most_used_first_then_by_name(self):
        models.add_book("A", "x", tags=["b", "a"])
        models.add_book("B", "x", tags=["b", "c"])
        models.add_book("C", "x", tags=["c", "d"])
        self.assertEqual(models.tag_counts(), [("b", 2), ("c", 2), ("a", 1), ("d", 1)])

    def test_books_with_tag_ignores_case(self):
        dune = models.add_book("Dune", "Herbert", tags=["sf"])
        models.add_book("Emma", "Austen", tags=["classic"])
        self.assertEqual(models.books_with_tag("SF"), [dune])


class TestTagsRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, title, author="x", tags=None):
        body = {"title": title, "author": author}
        if tags is not None:
            body["tags"] = tags
        return server.dispatch("POST", "/books", body)

    def test_post_books_returns_tags(self):
        status, book = self.post_book("Dune", "Herbert", tags=[" SF ", "sf", "classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = self.post_book("Dune")
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_are_400_and_add_nothing(self):
        self.assertEqual(self.post_book("Dune", tags=["two words"]),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(self.post_book("Dune", tags="sf"),
                         (400, {"error": "tags must be a list of words"}))
        self.assertEqual(self.post_book("Dune", tags=["a", "b", "c", "d", "e", "f"]),
                         (400, {"error": "too many tags"}))
        self.assertEqual(server.dispatch("GET", "/books")[1], [])

    def test_filter_by_tag_ignores_case(self):
        self.post_book("Dune", tags=["sf"])
        self.post_book("Emma", tags=["classic"])
        status, books = server.dispatch("GET", "/books?tag=SF")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune"])

    def test_paging_counts_only_the_tagged_books(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 2
        try:
            for i in range(5):
                self.post_book("plain%d" % i)
                self.post_book("sf%d" % i, tags=["sf"])
            _, page2 = server.dispatch("GET", "/books?tag=sf&page=2")
            self.assertEqual([b["title"] for b in page2], ["sf2", "sf3"])
            _, page3 = server.dispatch("GET", "/books?tag=sf&page=3")
            self.assertEqual([b["title"] for b in page3], ["sf4"])
        finally:
            config.PAGE_SIZE = old

    def test_get_tags(self):
        self.post_book("Dune", tags=["sf", "classic"])
        self.post_book("Emma", tags=["classic"])
        self.post_book("Ubik", tags=["sf"])
        self.post_book("Plain")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, [
            {"tag": "classic", "books": 2},
            {"tag": "sf", "books": 2},
        ]))

    def test_get_tags_is_empty_without_tags(self):
        self.post_book("Plain")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_with_tags(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual((code, lines), (0, ["added book 1"]))
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_add_book_with_a_bad_tag(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_add_book_with_a_tag_missing_its_word(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])

    def test_add_book_with_too_many_tags(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run_cli(*args)
        self.assertEqual((code, lines), (1, ["not added: too many tags"]))

    def test_books_lists_tags_in_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_books_with_tag(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert [sf]"])

    def test_books_tag_without_a_word_is_a_usage_error(self):
        code, lines = run_cli("books", "--tag")
        self.assertEqual(code, 2)
        self.assertEqual(lines, ["usage: books [--tag WORD]"])

    def test_tags_command(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        self.assertEqual(run_cli("tags"), (0, ["classic  2", "sf  1"]))

    def test_help_lists_the_new_commands(self):
        _, lines = run_cli()
        text = "\n".join(lines)
        self.assertIn("tags:", text)
        self.assertIn("--tag WORD", text)


if __name__ == "__main__":
    unittest.main()
