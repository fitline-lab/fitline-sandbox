import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestBookTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, tags, title="Dune", author="Herbert"):
        body = {"title": title, "author": author, "tags": tags}
        return server.dispatch("POST", "/books", body)

    def test_tags_are_stripped_lower_cased_and_kept_once_in_order(self):
        status, book = self.post_book([" SF ", "classic", "sf", "Classic", "epic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic", "epic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        _, books = server.dispatch("GET", "/books", None)
        self.assertEqual(books[0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",
            [1],
            [None],
            [""],
            ["   "],
            ["science fiction"],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = self.post_book(tags)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_allowed_length_is_kept(self):
        status, book = self.post_book(["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["x" * config.MAX_TAG_LENGTH])

    def test_too_many_different_tags_are_refused(self):
        status, data = self.post_book(["a", "b", "c", "d", "e", "f"])
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "too many tags"})
        self.assertEqual(models.BOOKS, [])

    def test_repeated_tags_do_not_count_towards_the_limit(self):
        status, book = self.post_book(["a", "b", "c", "d", "e", "A", "E"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a", "b", "c", "d", "e"])

    def test_the_limit_comes_from_config(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            self.assertEqual(self.post_book(["a", "b"])[0], 400)
            self.assertEqual(self.post_book(["a"])[0], 201)

    def test_books_are_filtered_by_tag_ignoring_case(self):
        self.post_book(["sf"], title="Dune")
        self.post_book(["cooking"], title="Soup")
        self.post_book(["SF", "classic"], title="Foundation")
        status, found = server.dispatch("GET", "/books?tag=Sf", None)
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in found], ["Dune", "Foundation"])

    def test_an_unknown_tag_gives_no_books(self):
        self.post_book(["sf"])
        self.assertEqual(server.dispatch("GET", "/books?tag=poetry", None), (200, []))

    def test_paging_counts_only_the_books_with_the_tag(self):
        for title in ["A", "B", "C", "D"]:
            self.post_book(["wanted"] if title in ("B", "D") else [], title=title)
        with mock.patch.object(config, "PAGE_SIZE", 1):
            _, first = server.dispatch("GET", "/books?tag=wanted", None)
            _, second = server.dispatch("GET", "/books?tag=wanted&page=2", None)
            _, third = server.dispatch("GET", "/books?tag=wanted&page=3", None)
        self.assertEqual([b["title"] for b in first], ["B"])
        self.assertEqual([b["title"] for b in second], ["D"])
        self.assertEqual(third, [])

    def test_tags_are_listed_most_used_first_then_by_name(self):
        self.post_book(["sf"], title="A")
        self.post_book(["cooking", "sf"], title="B")
        self.post_book(["art"], title="C")
        self.post_book(["cooking"], title="D")
        status, data = server.dispatch("GET", "/tags", None)
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("cooking", 2), ("sf", 2), ("art", 1)],
        )

    def test_tags_are_empty_when_no_book_has_one(self):
        self.post_book([])
        self.assertEqual(server.dispatch("GET", "/tags", None), (200, []))


class TestBookTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tag_options_after_the_author(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_are_not_added(self):
        argv = ["add-book", "Dune", "Herbert"]
        for tag in ["a", "b", "c", "d", "e", "f"]:
            argv += ["--tag", tag]
        code, lines = run_cli(*argv)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_books_line_shows_tags_in_square_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Soup", "Ada")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertTrue(lines[1].startswith("2  Soup, by Ada"))
        self.assertFalse(lines[1].endswith("]"))

    def test_books_with_a_tag_lists_only_those(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Soup", "Ada", "--tag", "cooking")
        _, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_command_lists_tags_with_counts(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Soup", "Ada", "--tag", "cooking", "--tag", "sf")
        _, lines = run_cli("tags")
        self.assertEqual(lines, ["sf  2", "cooking  1"])

    def test_books_with_a_bad_option_prints_usage(self):
        code, lines = run_cli("books", "--tag")
        self.assertEqual(code, 2)
        self.assertTrue(lines[0].startswith("usage: books"))

    def test_help_lists_the_new_command(self):
        _, lines = run_cli()
        self.assertTrue(any(line.startswith("  tags:") for line in lines))


if __name__ == "__main__":
    unittest.main()
