"""Book tags: the data, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def book(title="Dune", author="Herbert", **extra):
    return dict(title=title, author=author, **extra)


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post(self, body):
        return server.dispatch("POST", "/books", body)

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        status, data = self.post(book(tags=[" SF ", "classic", "sf", "  Classic"]))
        self.assertEqual(status, 201)
        self.assertEqual(data["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, data = self.post(book())
        self.assertEqual(status, 201)
        self.assertEqual(data["tags"], [])
        _, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["tags"], [])

    def test_a_null_tags_is_no_tags(self):
        self.assertEqual(self.post(book(tags=None))[0], 201)

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",                      # not a list
            [1],                       # not strings
            ["  "],                    # empty after stripping
            ["two words"],             # white space inside
            ["x" * (config.MAX_TAG_LENGTH + 1)],  # too long
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                self.assertEqual(
                    self.post(book(tags=tags)),
                    (400, {"error": "tags must be a list of words"}),
                )
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_allowed_length_is_kept(self):
        tag = "x" * config.MAX_TAG_LENGTH
        self.assertEqual(self.post(book(tags=[tag]))[1]["tags"], [tag])

    def test_too_many_tags_are_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(self.post(book(tags=tags)), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        self.assertEqual(self.post(book(tags=tags))[0], 201)

    def test_the_limits_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            self.assertEqual(self.post(book(tags=["a", "b"])), (400, {"error": "too many tags"}))

    def test_the_tag_filter_ignores_case_and_paging_counts_only_those(self):
        self.post(book("A", tags=["sf"]))
        self.post(book("B"))
        self.post(book("C", tags=["SF", "classic"]))
        self.post(book("D", tags=["sf"]))
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, first = server.dispatch("GET", "/books?tag=Sf")
            _, second = server.dispatch("GET", "/books?tag=sf&page=2")
        self.assertEqual([b["title"] for b in first], ["A", "C"])
        self.assertEqual([b["title"] for b in second], ["D"])

    def test_tags_lists_the_most_used_first_then_by_name(self):
        self.post(book("A", tags=["sf", "classic"]))
        self.post(book("B", tags=["sf", "bees"]))
        self.post(book("C", tags=["cats"]))
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("sf", 2), ("bees", 1), ("cats", 1), ("classic", 1)],
        )

    def test_tags_is_empty_when_no_book_has_tags(self):
        self.post(book())
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_add_book_takes_tags_after_the_author(self):
        code, text = self.run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual((code, text), (0, "added book 1\n"))
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, text = self.run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(text, "not added: tags must be a list of words\n")
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_option_without_a_word_is_a_bad_tag(self):
        code, text = self.run_cli("add-book", "Dune", "Herbert", "--tag")
        self.assertEqual((code, text), (1, "not added: tags must be a list of words\n"))

    def test_books_line_ends_with_the_tags_in_brackets(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        self.run_cli("add-book", "Emma", "Austen")
        _, text = self.run_cli("books")
        lines = text.splitlines()
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_books_with_tag_lists_only_those(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        self.run_cli("add-book", "Emma", "Austen")
        _, text = self.run_cli("books", "--tag", "SF")
        self.assertEqual(text, "1  Dune, by Herbert [sf]\n")

    def test_tags_prints_the_count_of_each_tag(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        self.run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, text = self.run_cli("tags")
        self.assertEqual(code, 0)
        self.assertEqual(text, "classic  2\nsf  1\n")

    def test_every_new_command_has_help(self):
        self.assertTrue(cli.COMMANDS["tags"][1])
        _, text = self.run_cli()
        self.assertIn("tags", text)
