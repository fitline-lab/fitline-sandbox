"""Book tags: POST /books, GET /books?tag=, GET /tags, and the commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def post_book(title="Dune", author="Herbert", **extra):
    body = {"title": title, "author": author}
    body.update(extra)
    return server.dispatch("POST", "/books", body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once_in_order(self):
        status, book = post_book(tags=["  SF ", "classic", "sf", "Classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = post_book()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertIn("tags", server.dispatch("GET", "/books")[1][0])

    def test_tags_that_are_not_a_list_of_words_are_refused(self):
        bad = [
            "sf",
            [1],
            None,
            [""],
            ["   "],
            ["two words"],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                self.assertEqual(
                    post_book(tags=tags),
                    (400, {"error": "tags must be a list of words"}),
                )
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_kept(self):
        status, book = post_book(tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["x" * config.MAX_TAG_LENGTH])

    def test_too_many_different_tags_are_refused(self):
        tags = ["a%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(post_book(tags=tags), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_limit(self):
        tags = ["a%d" % i for i in range(config.MAX_TAGS)] + ["a0", "A1"]
        status, book = post_book(tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(len(book["tags"]), config.MAX_TAGS)

    def test_the_limits_come_from_config(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            self.assertEqual(post_book(tags=["a", "b"]), (400, {"error": "too many tags"}))

    def test_books_can_be_filtered_by_tag_ignoring_case(self):
        post_book("Dune", tags=["sf"])
        post_book("Emma", "Austen", tags=["classic"])
        status, data = server.dispatch("GET", "/books?tag=SF")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Dune"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            for i in range(3):
                post_book("Other %d" % i)
            post_book("Dune", tags=["sf"])
            post_book("Foundation", tags=["sf"])
            post_book("Hyperion", tags=["sf"])
            _, first = server.dispatch("GET", "/books?tag=sf")
            _, second = server.dispatch("GET", "/books?tag=sf&page=2")
        self.assertEqual([b["title"] for b in first], ["Dune", "Foundation"])
        self.assertEqual([b["title"] for b in second], ["Hyperion"])

    def test_tags_lists_the_most_used_first_then_by_name(self):
        post_book("A", tags=["sf"])
        post_book("B", tags=["classic", "sf"])
        post_book("C", tags=["poetry"])
        post_book("D", tags=["classic"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("classic", 2), ("sf", 2), ("poetry", 1)],
        )

    def test_tags_is_empty_when_no_book_has_one(self):
        post_book()
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tag_options_after_the_author(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_on_the_command_line_are_refused(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_a_line_of_a_book_with_tags_ends_with_them_in_brackets(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertIn("1  Dune, by Herbert [sf, classic]", lines)
        self.assertIn("2  Emma, by Austen", lines)

    def test_books_with_a_tag_only(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_prints_each_tag_with_its_count(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_every_new_command_has_help_text(self):
        for name in ("tags", "books", "add-book"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)
        self.assertIn("--tag", cli.COMMANDS["books"][1])
        self.assertIn("--tag", cli.COMMANDS["add-book"][1])


if __name__ == "__main__":
    unittest.main()
