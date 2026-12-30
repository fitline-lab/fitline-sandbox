"""Book tags: the model, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def post_book(title="Dune", author="Herbert", **extra):
    body = {"title": title, "author": author}
    body.update(extra)
    return server.dispatch("POST", "/books", body)


def tags_of(data):
    return [b["tag"] for b in data]


class TestTagsOverHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        status, book = post_book(tags=[" Sci-Fi ", "classic", "SCI-FI", "  classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sci-fi", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = post_book()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        status, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",                       # not a list
            [1],                        # not strings
            [None],                     # not strings
            [""],                       # empty
            ["   "],                    # empty after strip
            ["two words"],              # white space inside
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = post_book(tags=tags)
                self.assertEqual(status, 400)
                self.assertEqual(data["error"], "tags must be a list of words")
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_maximum_length_is_fine(self):
        status, _ = post_book(tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_tags_are_refused(self):
        status, data = post_book(tags=["a", "b", "c", "d", "e", "f"])
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "too many tags")
        self.assertEqual(models.BOOKS, [])

    def test_duplicates_do_not_count_towards_the_maximum(self):
        status, book = post_book(tags=["a", "b", "c", "d", "e", "A"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a", "b", "c", "d", "e"])

    def test_the_limits_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            status, data = post_book(tags=["a", "b"])
            self.assertEqual(data["error"], "too many tags")

    def test_list_books_filters_by_tag_ignoring_case(self):
        post_book("Dune", tags=["SF"])
        post_book("Emma", "Austen", tags=["classic"])
        post_book("Foundation", "Asimov", tags=["sf", "classic"])
        status, data = server.dispatch("GET", "/books", None)
        self.assertEqual([b["title"] for b in data], ["Dune", "Emma", "Foundation"])
        status, data = server.dispatch("GET", "/books?tag=Sf", None)
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Dune", "Foundation"])
        status, data = server.dispatch("GET", "/books?tag=poetry", None)
        self.assertEqual(data, [])

    def test_paging_counts_only_the_books_with_the_tag(self):
        post_book("A", tags=["sf"])
        post_book("B")
        post_book("C", tags=["sf"])
        post_book("D", tags=["sf"])
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, page2 = server.dispatch("GET", "/books?tag=sf&page=2")
        self.assertEqual([b["title"] for b in page2], ["D"])

    def test_tags_lists_the_most_used_first_then_by_name(self):
        post_book("A", tags=["zeta", "alpha"])
        post_book("B", tags=["alpha", "beta"])
        post_book("C", tags=["beta", "gamma"])
        post_book("D", tags=["zeta"])
        status, data = server.dispatch("GET", "/tags", None)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("alpha", 2), ("beta", 2), ("zeta", 2), ("gamma", 1)],
        )

    def test_tags_is_empty_when_no_book_has_a_tag(self):
        post_book()
        self.assertEqual(server.dispatch("GET", "/tags", None), (200, []))


class TestTagsOnTheCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_add_book_takes_tag_options(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_on_the_command_line(self):
        args = ["add-book", "Dune", "Herbert"]
        for tag in ["a", "b", "c", "d", "e", "f"]:
            args += ["--tag", tag]
        code, lines = self.run_cli(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_a_tagged_book_line_ends_with_its_tags(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        _, lines = self.run_cli("books")
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" [sf, classic]"))

    def test_a_book_without_tags_has_no_brackets(self):
        self.run_cli("add-book", "Emma", "Austen")
        _, lines = self.run_cli("books")
        self.assertTrue(lines[0].startswith("1  Emma, by Austen"))
        self.assertNotIn("[", lines[0])

    def test_books_with_tag_lists_only_those_books(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        self.run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = self.run_cli("books", "--tag", "SF")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_prints_each_tag_with_its_count(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        self.run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = self.run_cli("tags")
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_help_lists_the_tags_command(self):
        out = io.StringIO()
        self.assertEqual(cli.main([], out), 2)
        self.assertIn("tags:", out.getvalue())


if __name__ == "__main__":
    unittest.main()
