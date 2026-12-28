"""Book tags: the HTTP routes and the command line."""

import io
import unittest

from shelf import cli, config, models, server


def add(title="Dune", author="Herbert", tags=None):
    body = {"title": title, "author": author}
    if tags is not None:
        body["tags"] = tags
    return server.dispatch("POST", "/books", body)


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_deduplicated_in_order(self):
        status, book = add(tags=["  SF ", "classic", "sf", "Classic"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = add()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_tags_must_be_a_list_of_words(self):
        bad = [
            "sf",                 # not a list
            [1],                  # not strings
            ["sf", None],
            [""],                 # empty
            ["   "],              # empty after strip
            ["two words"],        # white space inside
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = add(tags=tags)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_maximum_length_is_fine(self):
        status, _ = add(tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_tags_is_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        status, data = add(tags=tags)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "too many tags"})
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_maximum(self):
        tags = ["a", "A"] * config.MAX_TAGS
        status, book = add(tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a"])

    def test_books_can_be_filtered_by_tag_ignoring_case(self):
        add("Dune", tags=["SF"])
        add("Emma", tags=["classic"])
        status, data = server.dispatch("GET", "/books?tag=sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["Dune"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 2
        try:
            for i in range(3):
                add("Plain %d" % i)
            add("Tagged 1", tags=["x"])
            add("Tagged 2", tags=["x"])
            add("Tagged 3", tags=["x"])
            _, first = server.dispatch("GET", "/books?tag=x")
            _, second = server.dispatch("GET", "/books?tag=x&page=2")
            _, third = server.dispatch("GET", "/books?tag=x&page=3")
        finally:
            config.PAGE_SIZE = old
        self.assertEqual([b["title"] for b in first], ["Tagged 1", "Tagged 2"])
        self.assertEqual([b["title"] for b in second], ["Tagged 3"])
        self.assertEqual(third, [])

    def test_tags_route_counts_books_most_used_first(self):
        add("A", tags=["sf", "classic"])
        add("B", tags=["sf"])
        add("C", tags=["poetry", "classic"])
        add("D", tags=["zebra"])
        add("E", tags=["alpha"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            data,
            [
                {"tag": "classic", "books": 2},
                {"tag": "sf", "books": 2},
                {"tag": "alpha", "books": 1},
                {"tag": "poetry", "books": 1},
                {"tag": "zebra", "books": 1},
            ],
        )

    def test_tags_route_is_empty_without_tags(self):
        add("Plain")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tag_options_after_the_author(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added_and_says_why(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_on_the_command_line(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_a_tag_option_with_no_word_is_a_bad_tag(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])

    def test_book_lines_show_tags_in_brackets(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertTrue(lines[1].startswith("2  Emma, by Austen"))
        self.assertFalse(lines[1].endswith("]"))

    def test_books_with_a_tag_only(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        _, lines = run("books", "--tag", "SF")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_command_prints_counts_in_route_order(self):
        run("add-book", "A", "X", "--tag", "sf", "--tag", "classic")
        run("add-book", "B", "X", "--tag", "sf")
        code, lines = run("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["sf  2", "classic  1"])

    def test_help_lists_the_new_commands(self):
        code, lines = run()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("tags:", text)
        self.assertIn("--tag WORD", text)


if __name__ == "__main__":
    unittest.main()
