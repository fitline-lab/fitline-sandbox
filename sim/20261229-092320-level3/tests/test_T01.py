import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def book(title="Dune", author="Herbert", tags=None):
    body = {"title": title, "author": author}
    if tags is not None:
        body["tags"] = tags
    return server.dispatch("POST", "/books", body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestBookTagsAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once_in_order(self):
        status, data = book(tags=["  SF ", "classic", "sf", "Classic", "war"])
        self.assertEqual(status, 201)
        self.assertEqual(data["tags"], ["sf", "classic", "war"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, data = book()
        self.assertEqual(status, 201)
        self.assertEqual(data["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_tags_must_be_a_list_of_words(self):
        bad = ["sf", [["sf"]], [1], [""], ["   "], ["two words"], ["a\tb"], ["x" * 21]]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = book(tags=tags)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_kept(self):
        self.assertEqual(book(tags=["x" * config.MAX_TAG_LENGTH])[0], 201)

    def test_too_many_tags_is_refused_and_no_book_is_added(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(book(tags=tags), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeated_tags_do_not_count_as_too_many(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        self.assertEqual(book(tags=tags)[0], 201)

    def test_list_filters_by_tag_ignoring_case(self):
        book("Dune", "Herbert", ["SF"])
        book("Emma", "Austen", ["classic"])
        status, data = server.dispatch("GET", "/books?tag=sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Dune"])
        self.assertEqual(server.dispatch("GET", "/books?tag=Classic")[1][0]["title"], "Emma")

    def test_paging_counts_only_the_tagged_books(self):
        for i in range(3):
            book("Tagged %d" % i, "A", ["x"])
            book("Plain %d" % i, "A")
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, first = server.dispatch("GET", "/books?tag=x")
            _, second = server.dispatch("GET", "/books?tag=x&page=2")
        self.assertEqual([b["title"] for b in first], ["Tagged 0", "Tagged 1"])
        self.assertEqual([b["title"] for b in second], ["Tagged 2"])

    def test_tags_lists_counts_most_used_first_then_by_name(self):
        book("A", "x", ["b", "a"])
        book("B", "x", ["c", "b"])
        book("C", "x", ["d"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("b", 2), ("a", 1), ("c", 1), ("d", 1)],
        )

    def test_tags_is_empty_when_no_book_has_tags(self):
        book("A", "x")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestBookTagsCLI(unittest.TestCase):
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

    def test_too_many_tags_is_not_added(self):
        argv = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            argv += ["--tag", "t%d" % i]
        code, lines = run(*argv)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])
        self.assertEqual(models.BOOKS, [])

    def test_books_line_ends_with_the_tags_in_brackets(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" [sf, classic]"))
        self.assertFalse(lines[1].endswith("]"))

    def test_books_with_tag_lists_only_those_books(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = run("books", "--tag", "SF")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_command_prints_counts_in_get_tags_order(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = run("tags")
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_every_command_has_a_help_text(self):
        for name in ("books", "tags", "add-book"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)
        self.assertIn("--tag", cli.COMMANDS["books"][1])
        self.assertIn("--tag", cli.COMMANDS["add-book"][1])


if __name__ == "__main__":
    unittest.main()
