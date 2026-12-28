"""Book tags: the data, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


class TestTagData(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        book = models.add_book("Dune", "Herbert", tags=[" SF ", "classic", "sf", "Classic "])
        self.assertEqual(book.tags, ["sf", "classic"])

    def test_no_tags_gives_an_empty_list(self):
        self.assertEqual(models.add_book("Dune", "Herbert").tags, [])

    def test_a_bad_tag_is_refused_and_no_book_is_added(self):
        for bad in ([""], ["   "], ["two words"], ["x" * (config.MAX_TAG_LENGTH + 1)], "sf", [3]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
                    models.add_book("Dune", "Herbert", tags=bad)
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_kept(self):
        tag = "x" * config.MAX_TAG_LENGTH
        self.assertEqual(models.add_book("Dune", "Herbert", tags=[tag]).tags, [tag])

    def test_more_than_max_tags_is_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        with self.assertRaisesRegex(ValueError, "^too many tags$"):
            models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_toward_max_tags(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        self.assertEqual(len(models.add_book("Dune", "Herbert", tags=tags).tags), config.MAX_TAGS)

    def test_settings_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            with self.assertRaisesRegex(ValueError, "^too many tags$"):
                models.add_book("Dune", "Herbert", tags=["a", "b"])

    def test_tag_counts_most_used_first_then_by_name(self):
        models.add_book("A", "x", tags=["sf", "classic"])
        models.add_book("B", "x", tags=["sf", "bee"])
        models.add_book("C", "x", tags=["classic", "ant"])
        models.add_book("D", "x", tags=["zeta"])
        self.assertEqual(
            models.tag_counts(),
            [("classic", 2), ("sf", 2), ("ant", 1), ("bee", 1), ("zeta", 1)])


class TestTagRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, title, tags=None):
        body = {"title": title, "author": "A"}
        if tags is not None:
            body["tags"] = tags
        return server.dispatch("POST", "/books", body)

    def test_post_books_takes_tags_and_answers_them(self):
        status, book = self.post_book("Dune", [" SF", "sf", "Classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = self.post_book("Dune")
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        _, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["tags"], [])

    def test_a_bad_tag_answers_400_and_adds_nothing(self):
        self.assertEqual(
            self.post_book("Dune", "sf"),
            (400, {"error": "tags must be a list of words"}))
        self.assertEqual(
            self.post_book("Dune", ["two words"]),
            (400, {"error": "tags must be a list of words"}))
        self.assertEqual(server.dispatch("GET", "/books"), (200, []))

    def test_too_many_tags_answers_400_and_adds_nothing(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(self.post_book("Dune", tags), (400, {"error": "too many tags"}))
        self.assertEqual(server.dispatch("GET", "/books"), (200, []))

    def test_get_books_filters_by_tag_ignoring_case(self):
        self.post_book("Dune", ["sf"])
        self.post_book("Emma", ["classic"])
        self.post_book("Foundation", ["SF"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Foundation"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        for i in range(config.PAGE_SIZE):
            self.post_book("Other %d" % i)
        self.post_book("Dune", ["sf"])
        _, books = server.dispatch("GET", "/books?tag=sf")
        self.assertEqual([b["title"] for b in books], ["Dune"])

    def test_get_tags_lists_tags_with_counts(self):
        self.post_book("Dune", ["sf", "classic"])
        self.post_book("Emma", ["classic"])
        self.assertEqual(
            server.dispatch("GET", "/tags"),
            (200, [{"tag": "classic", "books": 2}, {"tag": "sf", "books": 1}]))

    def test_get_tags_is_empty_when_no_book_has_tags(self):
        self.post_book("Dune")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue().splitlines()

    def test_add_book_takes_tag_options(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual((code, lines), (0, ["added book 1"]))
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_add_book_with_a_bad_tag_is_not_added(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_add_book_with_too_many_tags_is_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = self.run_cli(*args)
        self.assertEqual((code, lines), (1, ["not added: too many tags"]))

    def test_books_lines_end_with_the_tags_in_brackets(self):
        models.add_book("Dune", "Herbert", tags=["sf", "classic"])
        models.add_book("Emma", "Austen")
        lines = self.run_cli("books")[1]
        self.assertIn("1  Dune, by Herbert [sf, classic]", lines)
        self.assertIn("2  Emma, by Austen", lines)
        self.assertNotIn("2  Emma, by Austen []", lines)

    def test_books_with_tag_lists_only_those_books(self):
        models.add_book("Dune", "Herbert", tags=["sf"])
        models.add_book("Emma", "Austen", tags=["classic"])
        lines = self.run_cli("books", "--tag", "SF")[1]
        self.assertEqual(lines, ["1  Dune, by Herbert [sf]"])

    def test_tags_prints_each_tag_with_its_count(self):
        models.add_book("Dune", "Herbert", tags=["sf", "classic"])
        models.add_book("Emma", "Austen", tags=["classic"])
        code, lines = self.run_cli("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_tags_is_listed_in_the_help(self):
        code, lines = self.run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.lstrip().startswith("tags:") for line in lines))


if __name__ == "__main__":
    unittest.main()
