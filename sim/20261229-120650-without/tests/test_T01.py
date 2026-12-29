"""Book tags: the data, the HTTP routes and the command line."""

import io
import unittest

from shelf import cli, config, models, server


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_tags_are_stripped_lower_cased_and_kept_once(self):
        book = models.add_book("Dune", "Herbert", tags=[" SF ", "classic", "sf"])
        self.assertEqual(book.tags, ["sf", "classic"])

    def test_no_tags_gives_an_empty_list(self):
        self.assertEqual(models.add_book("Dune", "Herbert").tags, [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",
            [""],
            ["   "],
            ["two words"],
            [5],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                with self.assertRaisesRegex(ValueError, "^tags must be a list of words$"):
                    models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_max_length_is_fine(self):
        tag = "x" * config.MAX_TAG_LENGTH
        self.assertEqual(models.add_book("Dune", "Herbert", tags=[tag]).tags, [tag])

    def test_too_many_tags_are_refused(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        with self.assertRaisesRegex(ValueError, "^too many tags$"):
            models.add_book("Dune", "Herbert", tags=tags)
        self.assertEqual(models.BOOKS, [])

    def test_repeats_do_not_count_towards_the_limit(self):
        tags = ["t%d" % i for i in range(config.MAX_TAGS)] + ["T0", "t1"]
        self.assertEqual(len(models.add_book("Dune", "Herbert", tags=tags).tags), config.MAX_TAGS)

    def test_settings_are_read_when_used(self):
        old = config.MAX_TAGS
        config.MAX_TAGS = 1
        try:
            with self.assertRaisesRegex(ValueError, "^too many tags$"):
                models.add_book("Dune", "Herbert", tags=["a", "b"])
        finally:
            config.MAX_TAGS = old


class TestTagsHTTP(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, **extra):
        body = {"title": "Dune", "author": "Herbert"}
        body.update(extra)
        return server.dispatch("POST", "/books", body)

    def test_post_books_takes_tags(self):
        status, book = self.post_book(tags=[" SF", "classic", "sf"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = self.post_book()
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_answer_400_and_add_nothing(self):
        self.assertEqual(
            self.post_book(tags="sf"),
            (400, {"error": "tags must be a list of words"}),
        )
        self.assertEqual(
            self.post_book(tags=["two words"]),
            (400, {"error": "tags must be a list of words"}),
        )
        tags = ["t%d" % i for i in range(config.MAX_TAGS + 1)]
        self.assertEqual(self.post_book(tags=tags), (400, {"error": "too many tags"}))
        self.assertEqual(server.dispatch("GET", "/books")[1], [])

    def test_get_books_filters_by_tag_ignoring_case(self):
        self.post_book(title="Dune", tags=["sf"])
        self.post_book(title="Emma", tags=["classic"])
        self.post_book(title="Foundation", tags=["SF", "classic"])
        status, books = server.dispatch("GET", "/books", None)
        self.assertEqual(status, 200)
        status, found = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in found], ["Dune", "Foundation"])

    def test_paging_counts_only_the_tagged_books(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 2
        try:
            for i in range(3):
                self.post_book(title="Plain %d" % i)
            self.post_book(title="Tagged 0", tags=["x"])
            self.post_book(title="Tagged 1", tags=["x"])
            self.post_book(title="Tagged 2", tags=["x"])
            _, page1 = server.dispatch("GET", "/books?tag=x")
            _, page2 = server.dispatch("GET", "/books?tag=x&page=2")
            _, page3 = server.dispatch("GET", "/books?tag=x&page=3")
            self.assertEqual([b["title"] for b in page1], ["Tagged 0", "Tagged 1"])
            self.assertEqual([b["title"] for b in page2], ["Tagged 2"])
            self.assertEqual(page3, [])
        finally:
            config.PAGE_SIZE = old

    def test_get_tags_counts_and_orders(self):
        self.post_book(title="A", tags=["sf", "classic"])
        self.post_book(title="B", tags=["sf"])
        self.post_book(title="C", tags=["poetry", "classic", "sf"])
        self.post_book(title="D", tags=["aaa"])
        self.post_book(title="E", tags=["zzz"])
        status, rows = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(r["tag"], r["books"]) for r in rows],
            [("sf", 3), ("classic", 2), ("aaa", 1), ("poetry", 1), ("zzz", 1)],
        )

    def test_get_tags_is_empty_when_no_book_has_tags(self):
        self.post_book()
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


class TestTagsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_book_takes_tags(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "SF", "--tag", "classic")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["added book 1"])
        self.assertEqual(models.BOOKS[0].tags, ["sf", "classic"])

    def test_a_bad_tag_is_not_added(self):
        code, lines = run("add-book", "Dune", "Herbert", "--tag", "two words")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: tags must be a list of words"])
        self.assertEqual(models.BOOKS, [])

    def test_too_many_tags_are_not_added(self):
        args = ["add-book", "Dune", "Herbert"]
        for i in range(config.MAX_TAGS + 1):
            args += ["--tag", "t%d" % i]
        code, lines = run(*args)
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["not added: too many tags"])
        self.assertEqual(models.BOOKS, [])

    def test_a_book_line_ends_with_its_tags(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run("add-book", "Emma", "Austen")
        _, lines = run("books")
        self.assertIn("1  Dune, by Herbert [sf, classic]", lines)
        self.assertIn("2  Emma, by Austen", lines)
        self.assertFalse(any(l.endswith("[]") for l in lines))

    def test_books_tag_lists_only_that_tag(self):
        run("add-book", "Dune", "Herbert", "--tag", "sf")
        run("add-book", "Emma", "Austen", "--tag", "classic")
        run("add-book", "Foundation", "Asimov", "--tag", "SF")
        _, lines = run("books", "--tag", "sf")
        self.assertEqual([l.split("  ")[0] for l in lines], ["1", "3"])
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith("[sf]"))

    def test_tags_command_prints_counts_in_order(self):
        run("add-book", "A", "X", "--tag", "classic", "--tag", "sf")
        run("add-book", "B", "Y", "--tag", "sf")
        code, lines = run("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["sf  2", "classic  1"])

    def test_commands_have_help_text(self):
        _, lines = run()
        self.assertTrue(any(l.startswith("  tags: ") for l in lines))
        self.assertTrue(any(l.startswith("  add-book: ") and "--tag" in l for l in lines))
        self.assertTrue(any(l.startswith("  books: ") and "--tag" in l for l in lines))


if __name__ == "__main__":
    unittest.main()
