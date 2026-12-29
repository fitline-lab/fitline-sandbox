"""Book tags: the models, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def post_book(**body):
    return server.dispatch("POST", "/books", body)


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_cleaned_and_kept_once_in_order(self):
        status, book = post_book(title="Dune", author="Herbert", tags=[" SF ", "classic", "sf"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = post_book(title="Dune", author="Herbert")
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        status, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",                      # not a list
            [3],                       # not a string
            [""],                      # empty
            ["   "],                   # empty after strip
            ["two words"],             # white space inside
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            status, data = post_book(title="Dune", author="Herbert", tags=tags)
            self.assertEqual(status, 400, tags)
            self.assertEqual(data, {"error": "tags must be a list of words"}, tags)
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_maximum_length_is_fine(self):
        status, book = post_book(title="Dune", author="Herbert",
                                 tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_different_tags_are_refused(self):
        status, data = post_book(title="Dune", author="Herbert",
                                 tags=["a", "b", "c", "d", "e", "f"])
        self.assertEqual((status, data), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeated_tags_do_not_count_towards_the_limit(self):
        tags = ["a", "b", "c", "d", "e", "a", "E"]
        status, book = post_book(title="Dune", author="Herbert", tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a", "b", "c", "d", "e"])

    def test_the_limits_come_from_config(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            status, data = post_book(title="Dune", author="Herbert", tags=["a", "b"])
        self.assertEqual((status, data), (400, {"error": "too many tags"}))

    def test_books_can_be_listed_by_tag_ignoring_case(self):
        post_book(title="Dune", author="Herbert", tags=["SF"])
        post_book(title="Emma", author="Austen", tags=["classic"])
        post_book(title="Neuromancer", author="Gibson", tags=["sf", "cyber"])
        status, books = server.dispatch("GET", "/books", None)
        titles = [b["title"] for b in books]
        self.assertEqual(titles, ["Dune", "Emma", "Neuromancer"])
        status, books = server.dispatch("GET", "/books?tag=Sf", None)
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Neuromancer"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            post_book(title="A", author="x", tags=["sf"])
            post_book(title="B", author="x")
            post_book(title="C", author="x", tags=["sf"])
            post_book(title="D", author="x", tags=["sf"])
            post_book(title="E", author="x", tags=["sf"])
            _, first = server.dispatch("GET", "/books?tag=sf", None)
            _, second = server.dispatch("GET", "/books?tag=sf&page=2", None)
            _, third = server.dispatch("GET", "/books?tag=sf&page=3", None)
        self.assertEqual([b["title"] for b in first], ["A", "C"])
        self.assertEqual([b["title"] for b in second], ["D", "E"])
        self.assertEqual(third, [])

    def test_tags_are_listed_most_used_first_then_by_name(self):
        post_book(title="A", author="x", tags=["sf", "classic"])
        post_book(title="B", author="x", tags=["sf"])
        post_book(title="C", author="x", tags=["horror", "classic"])
        post_book(title="D", author="x", tags=["zebra"])
        post_book(title="E", author="x", tags=["apple"])
        status, tags = server.dispatch("GET", "/tags", None)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in tags],
            [("classic", 2), ("sf", 2), ("apple", 1), ("horror", 1), ("zebra", 1)],
        )

    def test_no_tags_gives_an_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/tags", None), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tags_after_the_author(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_option_without_a_value_is_a_bad_tag(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])

    def test_too_many_tags_are_not_added(self):
        argv = ["add-book", "Dune", "Herbert"]
        for tag in ["a", "b", "c", "d", "e", "f"]:
            argv += ["--tag", tag]
        code, lines = run_cli(*argv)
        self.assertEqual((code, lines), (1, ["not added: too many tags"]))

    def test_book_lines_end_with_the_tags_in_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen")
        code, lines = run_cli("books")
        self.assertEqual(code, 0)
        # Other features may mark a line too, so check only the part this feature owns.
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"), lines[0])
        self.assertIn(" [sf, classic]", lines[0])
        self.assertTrue(lines[1].startswith("2  Emma, by Austen"), lines[1])
        self.assertNotIn("[", lines[1])

    def test_books_with_a_tag_lists_only_those(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertIn(" [sf]", lines[0])

    def test_tags_prints_the_count_of_each_tag(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Neuromancer", "Gibson", "--tag", "sf")
        code, lines = run_cli("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["sf  2", "classic  1"])

    def test_help_lists_the_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("tags:", text)
        self.assertIn("--tag WORD", text)


if __name__ == "__main__":
    unittest.main()
