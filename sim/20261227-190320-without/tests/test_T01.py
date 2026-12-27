"""Book tags: over HTTP and on the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    """Run the command line. Return (exit code, the lines it printed)."""
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, title="Dune", author="Herbert", **extra):
        body = {"title": title, "author": author}
        body.update(extra)
        return server.dispatch("POST", "/books", body)

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        status, book = self.post_book(tags=[" SF ", "classic", "sf", "Classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        _, book = self.post_book()
        self.assertEqual(book["tags"], [])
        _, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",             # not a list
            [1],              # not strings
            [" "],            # empty after strip
            ["two words"],    # white space inside
            ["x" * 21],       # too long
        ]
        for tags in bad:
            status, data = self.post_book(tags=tags)
            self.assertEqual(status, 400, tags)
            self.assertEqual(data, {"error": "tags must be a list of words"}, tags)
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_exactly_the_maximum_length_is_kept(self):
        status, book = self.post_book(tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["x" * config.MAX_TAG_LENGTH])

    def test_more_than_the_maximum_number_of_tags_is_refused(self):
        status, data = self.post_book(tags=["a", "b", "c", "d", "e", "f"])
        self.assertEqual((status, data), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeated_tags_do_not_count_twice_towards_the_maximum(self):
        status, book = self.post_book(tags=["a", "b", "c", "d", "e", "A", "B"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a", "b", "c", "d", "e"])

    def test_the_limits_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 2):
            status, data = self.post_book(tags=["a", "b", "c"])
            self.assertEqual(data, {"error": "too many tags"})
        with mock.patch.object(config, "MAX_TAG_LENGTH", 3):
            status, data = self.post_book(tags=["abcd"])
            self.assertEqual(data, {"error": "tags must be a list of words"})

    def test_books_are_filtered_by_tag_ignoring_case(self):
        self.post_book("Dune", tags=["SF"])
        self.post_book("Emma", tags=["classic"])
        self.post_book("Foundation", tags=["sf", "classic"])
        _, found = server.dispatch("GET", "/books", None)
        self.assertEqual(len(found), 3)
        _, found = server.dispatch("GET", "/books?tag=Sf", None)
        self.assertEqual([b["title"] for b in found], ["Dune", "Foundation"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        titles = ["A", "B", "C", "D", "E"]
        for i, title in enumerate(titles):
            self.post_book(title, tags=["sf"] if i % 2 == 0 else ["other"])
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, page1 = server.dispatch("GET", "/books?tag=sf&page=1", None)
            _, page2 = server.dispatch("GET", "/books?tag=sf&page=2", None)
            _, page3 = server.dispatch("GET", "/books?tag=sf&page=3", None)
        self.assertEqual([b["title"] for b in page1], ["A", "C"])
        self.assertEqual([b["title"] for b in page2], ["E"])
        self.assertEqual(page3, [])

    def test_tags_lists_each_tag_most_used_first(self):
        self.post_book("Dune", tags=["sf", "classic"])
        self.post_book("Emma", tags=["classic", "romance"])
        self.post_book("Hyperion", tags=["sf", "space"])
        self.post_book("Persuasion", tags=["romance", "classic"])
        status, tags = server.dispatch("GET", "/tags", None)
        self.assertEqual(status, 200)
        self.assertEqual(tags, [
            {"tag": "classic", "books": 3},
            {"tag": "romance", "books": 2},
            {"tag": "sf", "books": 2},
            {"tag": "space", "books": 1},
        ])

    def test_tags_is_empty_when_no_book_has_a_tag(self):
        self.post_book()
        self.assertEqual(server.dispatch("GET", "/tags", None), (200, []))


class TestTagsCommandLine(unittest.TestCase):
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

    def test_too_many_tags_is_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for tag in ["a", "b", "c", "d", "e", "f"]:
            args += ["--tag", tag]
        code, lines = run_cli(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_books_print_their_tags_in_square_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Hobbit", "Tolkien")
        _, lines = run_cli("books")
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert "))
        self.assertTrue(lines[0].endswith("[sf, classic]"))
        self.assertEqual(lines[1].split(" ")[0], "2")
        self.assertNotIn("[", lines[1])

    def test_books_with_a_tag_lists_only_those(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        run_cli("add-book", "Hyperion", "Simmons", "--tag", "SF")
        _, lines = run_cli("books", "--tag", "sf")
        self.assertEqual([line.split("  ")[0] for line in lines], ["1", "3"])

    def test_tags_prints_each_tag_with_its_count(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = run_cli("tags")
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_every_command_has_a_help_text(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        for name in cli.COMMANDS:
            self.assertTrue(any(line.startswith("  %s: " % name) for line in lines), name)


if __name__ == "__main__":
    unittest.main()
