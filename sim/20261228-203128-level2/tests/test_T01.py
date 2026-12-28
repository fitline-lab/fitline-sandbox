"""Book tags: the model, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def tag_pairs(data):
    """(tag, books) for each entry, so a test does not depend on other fields."""
    return [(t["tag"], t["books"]) for t in data]


class TestTagsModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        book = models.add_book("Dune", "Herbert", tags=[" SF ","classic", "sf", "Classic "])
        self.assertEqual(book.tags, ["sf", "classic"])

    def test_no_tags_gives_an_empty_list(self):
        self.assertEqual(models.add_book("Dune", "Herbert").tags, [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        for tags in ["sf", [1], [None], [""], ["   "], ["two words"], ["x" * (config.MAX_TAG_LENGTH + 1)]]:
            with self.subTest(tags=tags):
                with self.assertRaises(ValueError) as ctx:
                    models.add_book("Dune", "Herbert", tags=tags)
                self.assertEqual(str(ctx.exception), "tags must be a list of words")
                self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_fine(self):
        tag = "x" * config.MAX_TAG_LENGTH
        self.assertEqual(models.add_book("Dune", "Herbert", tags=[tag]).tags, [tag])

    def test_too_many_tags_are_refused(self):
        with self.assertRaises(ValueError) as ctx:
            models.add_book("Dune", "Herbert", tags=["t%d" % i for i in range(config.MAX_TAGS + 1)])
        self.assertEqual(str(ctx.exception), "too many tags")
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_maximum(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] + ["T0", "t1"]
        self.assertEqual(len(models.add_book("Dune", "Herbert", tags=tags).tags), config.MAX_TAGS)

    def test_settings_are_read_when_used(self):
        with mock.patch.object(config, "MAX_TAGS", 1):
            with self.assertRaises(ValueError):
                models.add_book("Dune", "Herbert", tags=["a", "b"])


class TestTagsRoutes(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_post_books_takes_tags_and_get_books_shows_them(self):
        status, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert", "tags": ["SF"]})
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf"])
        _, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["tags"], ["sf"])

    def test_a_book_without_tags_has_an_empty_list(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        self.assertEqual(book["tags"], [])

    def test_bad_tags_answer_400_and_add_nothing(self):
        status, data = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert", "tags": "sf"})
        self.assertEqual((status, data["error"]), (400, "tags must be a list of words"))
        status, data = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert", "tags": ["a b"]})
        self.assertEqual((status, data["error"]), (400, "tags must be a list of words"))
        status, data = server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Herbert", "tags": ["a", "b", "c", "d", "e", "f"]}
        )
        self.assertEqual((status, data["error"]), (400, "too many tags"))
        self.assertEqual(models.BOOKS, [])

    def test_get_books_with_tag_filters_ignoring_case(self):
        server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert", "tags": ["sf"]})
        server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen", "tags": ["classic"]})
        _, data = server.dispatch("GET", "/books?tag=SF")
        self.assertEqual([b["title"] for b in data], ["Dune"])
        self.assertEqual(server.dispatch("GET", "/books?tag=nothing"), (200, []))

    def test_paging_counts_only_the_books_with_the_tag(self):
        for title in ["A", "B", "C", "D"]:
            tags = ["sf"] if title in ("B", "D") else []
            server.dispatch("POST", "/books", {"title": title, "author": "x", "tags": tags})
        with mock.patch.object(config, "PAGE_SIZE", 1):
            _, second = server.dispatch("GET", "/books?tag=sf&page=2")
        self.assertEqual([b["title"] for b in second], ["D"])

    def test_get_tags_counts_and_orders(self):
        server.dispatch("POST", "/books", {"title": "A", "author": "x", "tags": ["sf", "classic"]})
        server.dispatch("POST", "/books", {"title": "B", "author": "x", "tags": ["sf"]})
        server.dispatch("POST", "/books", {"title": "C", "author": "x", "tags": ["art", "classic"]})
        server.dispatch("POST", "/books", {"title": "D", "author": "x", "tags": ["zen"]})
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(tag_pairs(data), [("classic", 2), ("sf", 2), ("art", 1), ("zen", 1)])

    def test_get_tags_is_empty_without_tags(self):
        server.dispatch("POST", "/books", {"title": "A", "author": "x"})
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_add_book_with_tags(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual((code, lines), (0, ["added book 1"]))
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_add_book_with_a_bad_tag_is_not_added(self):
        code, lines = self.run_cli("add-book", "Dune", "Herbert", "--tag", "a b")
        self.assertEqual((code, lines), (1, ["not added: tags must be a list of words"]))
        self.assertEqual(models.BOOKS, [])

    def test_add_book_with_too_many_tags_is_not_added(self):
        argv = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            argv += ["--tag", "t%d" % i]
        code, lines = self.run_cli(*argv)
        self.assertEqual((code, lines), (1, ["not added: too many tags"]))
        self.assertEqual(models.BOOKS, [])

    def test_books_lists_tags_in_square_brackets(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        self.run_cli("add-book", "Emma", "Austen")
        _, lines = self.run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_books_with_tag_lists_only_those(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        self.run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = self.run_cli("books", "--tag", "SF")
        self.assertEqual(lines, ["1  Dune, by Herbert [sf]"])

    def test_tags_command_prints_counts(self):
        self.run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        self.run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        self.run_cli("add-book", "Ubik", "Dick", "--tag", "art")
        _, lines = self.run_cli("tags")
        self.assertEqual(lines, ["classic  2", "art  1", "sf  1"])

    def test_every_command_has_help(self):
        for name, (_, text) in cli.COMMANDS.items():
            with self.subTest(command=name):
                self.assertTrue(text)
        _, lines = self.run_cli()
        self.assertIn("  tags: list the tags and how many books have each", lines)


if __name__ == "__main__":
    unittest.main()
