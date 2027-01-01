"""Book tags: POST /books, GET /books?tag=, GET /tags, and the commands."""

import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add(title="Dune", author="Herbert", **extra):
    body = {"title": title, "author": author}
    body.update(extra)
    return server.dispatch("POST", "/books", body)


class TestTagsOnBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once_in_order(self):
        status, book = add(tags=["  SF ", "classic", "sf", "Classic "])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = add()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",
            [1],
            [""],
            ["   "],
            ["two words"],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = add(tags=tags)
                self.assertEqual(status, 400)
                self.assertEqual(data, {"error": "tags must be a list of words"})
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_are_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(add(tags=tags), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_toward_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] + ["T0", "t1"]
        status, book = add(tags=tags)
        self.assertEqual(status, 201)
        self.assertEqual(len(book["tags"]), config.MAX_TAGS)

    def test_settings_are_read_when_used(self):
        old = config.MAX_TAGS
        try:
            config.MAX_TAGS = 1
            self.assertEqual(add(tags=["a", "b"]), (400, {"error": "too many tags"}))
        finally:
            config.MAX_TAGS = old

    def test_filter_by_tag_ignores_case_and_counts_only_those_books(self):
        add("Dune", "Herbert", tags=["sf"])
        add("Emma", "Austen", tags=["classic"])
        add("Neuromancer", "Gibson", tags=["SF", "cyber"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Neuromancer"])

    def test_paging_counts_only_the_tagged_books(self):
        old = config.PAGE_SIZE
        try:
            config.PAGE_SIZE = 1
            add("A", "x", tags=["sf"])
            add("B", "x")
            add("C", "x", tags=["sf"])
            _, page = server.dispatch("GET", "/books?tag=sf&page=2")
            self.assertEqual([b["title"] for b in page], ["C"])
        finally:
            config.PAGE_SIZE = old

    def test_tags_list_counts_most_used_first_then_by_name(self):
        add("A", "x", tags=["sf", "zeta"])
        add("B", "x", tags=["sf", "alpha"])
        add("C", "x", tags=["beta", "zeta"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(t["tag"], t["books"]) for t in data],
            [("sf", 2), ("zeta", 2), ("alpha", 1), ("beta", 1)],
        )

    def test_tags_list_is_empty_without_tags(self):
        add()
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tag_options_after_the_author(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_add_book_with_a_bad_tag_is_not_added(self):
        code, lines = run_cli("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_add_book_with_too_many_tags_is_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run_cli(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])
        self.assertEqual(models.BOOKS, [])

    def test_books_line_shows_tags_in_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_books_with_tag_lists_only_those_books(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert [sf]"])

    def test_tags_command_prints_counts_in_list_order(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic", "--tag", "sf")
        code, lines = run_cli("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["sf  2", "classic  1"])

    def test_commands_have_help_text(self):
        for name in ("books", "tags", "add-book"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)
        self.assertIn("--tag", cli.COMMANDS["add-book"][1])
        self.assertIn("--tag", cli.COMMANDS["books"][1])


if __name__ == "__main__":
    unittest.main()
