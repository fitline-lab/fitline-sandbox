import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author):
    return models.add_book(title, author)


def lend(book):
    member = models.add_member("Ada")
    models.lend(book.id, member.id)


def titles(data):
    return [b["title"] for b in data]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestBooksAPI(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("Emma", "Austen")
        self.children = add("Children of Dune", "frank herbert")
        self.ayla = add("Ayla", "Auel")
        lend(self.dune)

    def get(self, target):
        return server.dispatch("GET", target)

    def test_q_matches_title_or_author_ignoring_case(self):
        status, data = self.get("/books?q=DUNE")
        self.assertEqual(status, 200)
        self.assertEqual(titles(data), ["Dune", "Children of Dune"])
        _, data = self.get("/books?q=herbert")
        self.assertEqual(titles(data), ["Dune", "Children of Dune"])

    def test_sort_by_title_ignores_case(self):
        _, data = self.get("/books?sort=title")
        self.assertEqual(titles(data), ["Ayla", "Children of Dune", "Dune", "Emma"])

    def test_sort_by_author_ignores_case(self):
        _, data = self.get("/books?sort=author")
        self.assertEqual(
            [b["author"] for b in data],
            ["Auel", "Austen", "frank herbert", "Herbert"],
        )

    def test_sort_ties_go_by_id(self):
        models.reset()
        first = add("same", "Zed")
        second = add("SAME", "Zed")
        _, data = self.get("/books?sort=title")
        self.assertEqual([b["id"] for b in data], [first.id, second.id])

    def test_no_sort_keeps_id_order(self):
        _, data = self.get("/books")
        ids = [b["id"] for b in data]
        self.assertEqual(ids, sorted(ids))

    def test_bad_sort_is_400(self):
        self.assertEqual(
            self.get("/books?sort=year"),
            (400, {"error": "sort must be title or author"}),
        )

    def test_available_yes_and_no(self):
        _, data = self.get("/books?available=yes")
        self.assertEqual(len(data), 3)
        self.assertNotIn("Dune", titles(data))
        _, data = self.get("/books?available=no")
        self.assertEqual(titles(data), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(
            self.get("/books?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    def test_filters_combine(self):
        _, data = self.get("/books?q=dune&available=yes&sort=title")
        self.assertEqual(titles(data), ["Children of Dune"])

    def test_book_has_available_flag(self):
        _, data = self.get("/books?q=dune&sort=title")
        by_title = {b["title"]: b for b in data}
        self.assertIs(by_title["Dune"]["available"], False)
        self.assertIs(by_title["Children of Dune"]["available"], True)
        status, created = server.dispatch("POST", "/books", {"title": "New", "author": "X"})
        self.assertEqual(status, 201)
        self.assertIs(created["available"], True)

    def test_per_page_counts_only_the_filtered_books(self):
        _, page1 = self.get("/books?q=dune&per_page=1")
        _, page2 = self.get("/books?q=dune&per_page=1&page=2")
        _, page3 = self.get("/books?q=dune&per_page=1&page=3")
        self.assertEqual(titles(page1), ["Dune"])
        self.assertEqual(titles(page2), ["Children of Dune"])
        self.assertEqual(page3, [])

    def test_per_page_sets_the_page_size(self):
        _, data = self.get("/books?per_page=2")
        self.assertEqual(len(data), 2)
        _, data = self.get("/books?per_page=%d" % config.MAX_PAGE_SIZE)
        self.assertEqual(len(data), len(models.BOOKS))

    def test_per_page_out_of_range_is_400(self):
        message = {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        for value in ["0", "51", "abc"]:
            self.assertEqual(self.get("/books?per_page=%s" % value), (400, message))

    def test_per_page_limit_is_read_from_config_when_used(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 3):
            self.assertEqual(
                self.get("/books?per_page=4"),
                (400, {"error": "per_page must be a number from 1 to 3"}),
            )
            self.assertEqual(len(self.get("/books?per_page=3")[1]), 3)

    def test_default_page_size_is_used_without_per_page(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, data = self.get("/books")
            self.assertEqual(len(data), 2)

    def test_authors_one_per_author_with_counts(self):
        status, data = self.get("/authors")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(a["author"], a["books"]) for a in data],
            [("Auel", 1), ("Austen", 1), ("frank herbert", 1), ("Herbert", 1)],
        )

    def test_authors_counts_all_books_of_one_author(self):
        add("Another", "Herbert")
        _, data = self.get("/authors")
        counts = {a["author"]: a["books"] for a in data}
        self.assertEqual(counts["Herbert"], 2)


class TestBooksCLI(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        add("Emma", "Austen")
        lend(self.dune)

    def test_lent_book_line_ends_with_out(self):
        _, lines = run_cli("books")
        dune = [l for l in lines if "Dune" in l]
        self.assertEqual(len(dune), 1)
        self.assertTrue(dune[0].endswith(" (out)"))

    def test_book_not_lent_has_no_out_mark(self):
        _, lines = run_cli("books")
        emma = [l for l in lines if "Emma" in l]
        self.assertEqual(len(emma), 1)
        self.assertFalse(emma[0].endswith(" (out)"))

    def test_books_sort_option(self):
        code, lines = run_cli("books", "--sort", "author")
        self.assertEqual(code, 0)
        self.assertIn("Austen", lines[0])
        self.assertIn("Herbert", lines[1])

    def test_books_bad_sort_prints_message_and_returns_1(self):
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_books_available_option(self):
        code, lines = run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Emma", lines[0])
        self.assertFalse(lines[0].endswith(" (out)"))

    def test_search_prints_matching_books(self):
        code, lines = run_cli("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertTrue(lines[0].endswith(" (out)"))

    def test_search_joins_words_with_spaces(self):
        add("Little Women", "Alcott")
        code, lines = run_cli("search", "little", "women")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Little Women, by Alcott", lines[0])

    def test_search_no_match(self):
        code, lines = run_cli("search", "nothing-like-this")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors_prints_name_and_count(self):
        add("Second", "Herbert")
        code, lines = run_cli("authors")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["Austen  1", "Herbert  2"])

    def test_help_lists_new_commands(self):
        out = io.StringIO()
        cli.main([], out)
        text = out.getvalue()
        for name in ["search", "authors", "books"]:
            self.assertIn("  %s:" % name, text)


if __name__ == "__main__":
    unittest.main()
