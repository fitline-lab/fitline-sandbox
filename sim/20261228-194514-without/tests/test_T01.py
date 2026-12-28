"""Book tags: the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


ABSENT = object()


def add(title="Dune", author="Herbert", tags=ABSENT):
    body = {"title": title, "author": author}
    if tags is not ABSENT:
        body["tags"] = tags
    return server.dispatch("POST", "/books", body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once(self):
        book = models.add_book("Dune", "Herbert", tags=[" SF ", "sf", "Classic"])
        self.assertEqual(book.tags, ["sf", "classic"])

    def test_a_book_without_tags_has_none(self):
        self.assertEqual(models.add_book("Dune", "Herbert").tags, [])

    def test_a_bad_tag_adds_no_book(self):
        for tags in (["a b"], [""], ["   "], ["x" * (config.MAX_TAG_LENGTH + 1)], "sf", [1]):
            with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
                models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_the_longest_tag_is_allowed(self):
        models.add_book("Dune", "Herbert", tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(len(models.BOOKS), 1)

    def test_too_many_tags_adds_no_book(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        with self.assertRaisesRegex(ValueError, "^too many tags$"):
            models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_toward_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] + ["T0", "t1"]
        self.assertEqual(len(models.add_book("Dune", "Herbert", tags=tags).tags), config.MAX_TAGS)

    def test_settings_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            with self.assertRaisesRegex(ValueError, "too many tags"):
                models.add_book("Dune", "Herbert", tags=["a", "b"])


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_post_books_takes_tags(self):
        status, book = add(tags=["SF", "classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_book_without_tags_has_an_empty_list(self):
        status, book = add()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        status, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["tags"], [])

    def test_bad_tags_answer_400(self):
        for tags in (["a b"], [""], "sf", None, [3], ["x" * 21]):
            self.assertEqual(add(tags=tags),
                             (400, {"error": "tags must be a list of words"}))
        self.assertEqual(server.dispatch("GET", "/books")[1], [])

    def test_too_many_tags_answer_400(self):
        tags = ["a", "b", "c", "d", "e", "f"]
        self.assertEqual(add(tags=tags), (400, {"error": "too many tags"}))
        self.assertEqual(server.dispatch("GET", "/books")[1], [])

    def test_get_books_filters_by_tag_ignoring_case(self):
        add("Dune", tags=["sf"])
        add("Emma", tags=["classic"])
        add("Hyperion", tags=["SF", "classic"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Hyperion"])

    def test_paging_counts_only_the_tagged_books(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            for i in range(5):
                add("Book %d" % i, tags=["x"] if i % 2 else [])
            add("Last", tags=["x"])
            _, page = server.dispatch("GET", "/books?tag=x&page=2")
            self.assertEqual([b["title"] for b in page], ["Last"])
            _, first = server.dispatch("GET", "/books?tag=x")
            self.assertEqual([b["title"] for b in first], ["Book 1", "Book 3"])

    def test_get_tags_counts_and_orders(self):
        add("Dune", tags=["sf", "classic"])
        add("Emma", tags=["classic"])
        add("Foo", tags=["zeta"])
        add("Bar", tags=["alpha"])
        status, tags = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(tags, [
            {"tag": "classic", "books": 2},
            {"tag": "alpha", "books": 1},
            {"tag": "sf", "books": 1},
            {"tag": "zeta", "books": 1},
        ])

    def test_get_tags_is_empty_without_tags(self):
        add()
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tags_after_the_author(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_bad_tag_is_not_added(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "a b")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_is_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_books_lists_tags_in_brackets(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertIn("1  Dune, by Herbert [sf, classic]", lines)
        self.assertIn("2  Emma, by Austen", lines)

    def test_books_with_tag_lists_only_those(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen")
        code, lines = run("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert [sf]"])

    def test_tags_prints_counts_in_order(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_help_lists_the_new_commands(self):
        _, lines = run()
        text = "\n".join(lines)
        self.assertIn("tags", text)
        self.assertIn("--tag WORD", text)


if __name__ == "__main__":
    unittest.main()
