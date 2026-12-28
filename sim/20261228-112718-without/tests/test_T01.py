import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestTagsAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def post_book(self, title, author="Herbert", **extra):
        body = {"title": title, "author": author}
        body.update(extra)
        return server.dispatch("POST", "/books", body)

    def test_tags_are_stripped_lower_cased_and_deduplicated(self):
        status, book = self.post_book("Dune", tags=["  SF ", "classic", "sf"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["sf", "classic"])

    def test_a_book_without_tags_has_an_empty_list(self):
        status, book = self.post_book("Dune")
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], [])
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["tags"], [])

    def test_bad_tags_are_refused_and_no_book_is_added(self):
        bad = [
            "sf",
            ["", "sf"],
            ["   "],
            ["two words"],
            [5],
            ["x" * (config.MAX_TAG_LENGTH + 1)],
        ]
        for tags in bad:
            with self.subTest(tags=tags):
                status, data = self.post_book("Dune", tags=tags)
                self.assertEqual((status, data), (400, {"error": "tags must be a list of words"}))
        self.assertEqual(models.BOOKS, [])

    def test_a_tag_of_the_longest_length_is_allowed(self):
        status, _ = self.post_book("Dune", tags=["x" * config.MAX_TAG_LENGTH])
        self.assertEqual(status, 201)

    def test_too_many_different_tags_are_refused(self):
        status, data = self.post_book("Dune", tags=["a", "b", "c", "d", "e", "f"])
        self.assertEqual((status, data), (400, {"error": "too many tags"}))
        self.assertEqual(models.BOOKS, [])

    def test_repeated_tags_do_not_count_towards_the_maximum(self):
        status, book = self.post_book("Dune", tags=["a", "b", "c", "d", "e", "A"])
        self.assertEqual(status, 201)
        self.assertEqual(book["tags"], ["a", "b", "c", "d", "e"])

    def test_filter_by_tag_ignores_case_and_counts_only_that_tag(self):
        self.post_book("Dune", tags=["sf"])
        self.post_book("Emma", "Austen", tags=["classic"])
        self.post_book("Foundation", "Asimov", tags=["SF"])
        status, books = server.dispatch("GET", "/books?tag=Sf")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["Dune", "Foundation"])

    def test_paging_counts_only_the_books_with_the_tag(self):
        for i in range(config.PAGE_SIZE):
            self.post_book("Plain %d" % i)
        self.post_book("Tagged", tags=["sf"])
        _, books = server.dispatch("GET", "/books?tag=sf")
        self.assertEqual([b["title"] for b in books], ["Tagged"])

    def test_tags_lists_counts_most_used_first_then_by_name(self):
        self.post_book("Dune", tags=["sf", "classic"])
        self.post_book("Emma", "Austen", tags=["classic", "romance"])
        self.post_book("Foundation", "Asimov", tags=["sf"])
        self.post_book("Hyperion", "Simmons", tags=["zeta", "alpha"])
        status, data = server.dispatch("GET", "/tags")
        self.assertEqual(status, 200)
        counts = [(item["tag"], item["books"]) for item in data]
        self.assertEqual(counts, [
            ("classic", 2), ("sf", 2),
            ("alpha", 1), ("romance", 1), ("zeta", 1),
        ])

    def test_tags_is_empty_when_no_book_has_tags(self):
        self.post_book("Dune")
        self.assertEqual(server.dispatch("GET", "/tags"), (200, []))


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

    def test_books_lists_tags_in_square_brackets(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert [sf, classic]")
        self.assertEqual(lines[1], "2  Emma, by Austen")
        self.assertFalse(lines[1].endswith(" "))

    def test_books_with_tag_lists_only_those_books(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run_cli("books", "--tag", "SF")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))

    def test_tags_prints_counts_in_the_order_of_get_tags(self):
        run_cli("add-book", "Dune", "Herbert", "--tag", "sf", "--tag", "classic")
        run_cli("add-book", "Emma", "Austen", "--tag", "classic")
        code, lines = run_cli("tags")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["classic  2", "sf  1"])

    def test_every_command_has_help_text(self):
        for name in ("books", "tags", "add-book"):
            with self.subTest(command=name):
                _, text = cli.COMMANDS[name]
                self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
