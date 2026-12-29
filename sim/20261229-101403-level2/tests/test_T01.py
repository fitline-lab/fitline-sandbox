"""Book tags: the HTTP routes and the command line."""

import io
import unittest

from shelf import cli, config, models, server


def post_book(title, author, **extra):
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

    def test_tags_are_stripped_lowered_and_kept_once_in_order(self):
        status, book = post_book("Dune", "Herbert", tags=[" SF ", "classic", "sf", "Classic "])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = post_book("Dune", "Herbert")
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad_lists = [
            "sf",
            [1],
            ["sf", None],
            [""],
            ["   "],
            ["two words"],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad_lists:
            with self.subTest(tags=tags):
                status, data = post_book("Dune", "Herbert", tags=tags)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_allowed(self):
        status, _ = post_book("Dune", "Herbert", tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_different_tags_are_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        status, data = post_book("Dune", "Herbert", tags=tags)
        self.assertEqual((status, data), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_maximum(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] * 2
        status, book = post_book("Dune", "Herbert", tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(len(book["tags"]), config.MAX_TAGS)

    def test_books_can_be_filtered_by_tag_ignoring_case(self):
        post_book("Dune", "Herbert", tags=["sf"])
        post_book("Emma", "Austen", tags=["classic"])
        post_book("Foundation", "Asimov", tags=["SF", "classic"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Foundation"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        size = config.PAGE_SIZE
        for i in range(size):
            post_book("Other %d" % i, "A", tags=["other"])
        post_book("Dune", "Herbert", tags=["sf"])
        post_book("Foundation", "Asimov", tags=["sf"])
        _, page = server.dispatch("GET", "/books?tag=sf&page=1")
        self.assertEqual([b["title"] for b in page], ["Dune", "Foundation"])
        _, empty = server.dispatch("GET", "/books?tag=sf&page=2")
        self.assertEqual(empty, [])

    def test_tags_lists_each_tag_with_its_book_count(self):
        post_book("Dune", "Herbert", tags=["sf", "classic"])
        post_book("Emma", "Austen", tags=["classic"])
        post_book("Foundation", "Asimov", tags=["sf"])
        post_book("Zoo", "Anon", tags=["zoo"])
        post_book("Ant", "Anon", tags=["ant"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("classic", 2), ("sf", 2), ("ant", 1), ("zoo", 1)],
        )

    def test_tags_is_empty_when_no_book_has_one(self):
        post_book("Dune", "Herbert")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tags_after_the_author(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added_and_says_why(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_option_with_no_word_is_a_bad_tag(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])

    def test_too_many_tags_on_the_command_line(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])

    def test_a_book_with_tags_ends_its_line_with_them_in_brackets(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")
        self.assertFalse(lines[1].endswith("]"))

    def test_books_with_a_tag_lists_only_those_books(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        run("add-book", "Foundation", "Asimov", "--tag", "SF")
        code, lines = run("books", "--tag", "sf")
        self.assertEqual(code, 0)
        self.assertEqual(
            [line.split("  ", 1)[0] for line in lines], ["1", "3"]
        )
        self.assertIn("Dune, by Herbert [sf]", lines[0])
        self.assertIn("Foundation, by Asimov [sf]", lines[1])

    def test_tags_command_prints_tag_and_count_in_the_order_of_get_tags(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        run("add-book", "Foundation", "Asimov", "--tag", "sf")
        run("add-book", "Ant", "Anon", "--tag", "ant")
        _, lines = run("tags")
        self.assertEqual(lines, ["classic  2", "sf  2", "ant  1"])

    def test_help_lists_the_tags_command(self):
        code, lines = run()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("tags:") for line in lines))


if __name__ == "__main__":
    unittest.main()
