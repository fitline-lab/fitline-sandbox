import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def titles(books):
    return [b["title"] for b in books]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("Emma", "Austen")
        self.arrakis = add("arrakis tales", "Zed")
        self.ada = server.dispatch("POST", "/members", {"name": "Ada"})[1]

    def lend(self, book):
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": self.ada["id"]})

    def get(self, query):
        return server.dispatch("GET", "/books" + query)

    def test_q_matches_title_or_author_ignoring_case(self):
        status, books = self.get("?q=DUNE")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["Dune"])
        self.assertEqual(titles(self.get("?q=austen")[1]), ["Emma"])
        self.assertEqual(titles(self.get("?q=arr")[1]), ["arrakis tales"])

    def test_sort_by_title_and_author_ignoring_case(self):
        self.assertEqual(titles(self.get("?sort=title")[1]), ["arrakis tales", "Dune", "Emma"])
        authors = [b["author"] for b in self.get("?sort=author")[1]]
        self.assertEqual(authors, ["Austen", "Herbert", "Zed"])

    def test_no_sort_keeps_id_order(self):
        self.assertEqual(titles(self.get("?")[1]), ["Dune", "Emma", "arrakis tales"])

    def test_bad_sort_is_400(self):
        self.assertEqual(
            self.get("?sort=year"),
            (400, {"error": "sort must be title or author"}),
        )

    def test_available_filters(self):
        self.lend(self.dune)
        self.assertEqual(titles(self.get("?available=yes")[1]), ["Emma", "arrakis tales"])
        self.assertEqual(titles(self.get("?available=no")[1]), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(
            self.get("?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    def test_book_has_available_flag(self):
        self.lend(self.dune)
        by_title = {b["title"]: b for b in self.get("?")[1]}
        self.assertIs(by_title["Dune"]["available"], False)
        self.assertIs(by_title["Emma"]["available"], True)

    def test_options_combine_and_paging_counts_what_is_left(self):
        add("Dune Messiah", "Herbert")
        self.lend(self.dune)
        status, books = self.get("?q=dune&available=yes&per_page=1&page=1")
        self.assertEqual((status, titles(books)), (200, ["Dune Messiah"]))
        self.assertEqual(self.get("?q=dune&available=yes&per_page=1&page=2")[1], [])

    def test_per_page_sets_the_page_size(self):
        for i in range(3):
            add("Book %d" % i, "Writer")
        self.assertEqual(len(self.get("?per_page=2")[1]), 2)
        self.assertEqual(len(self.get("?per_page=2&page=2")[1]), 2)

    def test_per_page_limits_are_checked(self):
        message = {"error": "per_page must be a number from 1 to 50"}
        for value in ("0", "51", "many"):
            self.assertEqual(self.get("?per_page=" + value), (400, message))

    def test_per_page_limit_comes_from_config(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 7):
            status, data = self.get("?per_page=8")
        self.assertEqual(status, 400)
        self.assertIn("1 to 7", data["error"])

    def test_authors_route_counts_books_by_author(self):
        add("Persuasion", "austen")
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        pairs = [(a["author"], a["books"]) for a in data]
        self.assertEqual(pairs, [("Austen", 1), ("austen", 1), ("Herbert", 1), ("Zed", 1)])

    def test_cli_search_matches_q(self):
        code, lines = run_cli("search", "dune")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert"])

    def test_cli_search_with_no_match(self):
        code, lines = run_cli("search", "nothing", "here")
        self.assertEqual(code, 0)
        self.assertIn("no books found", lines)

    def test_cli_books_sort_and_available(self):
        self.lend(self.dune)
        code, lines = run_cli("books", "--sort", "title")
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "3  arrakis tales, by Zed")
        code, lines = run_cli("books", "--available")
        self.assertEqual([l for l in lines if "Dune" in l], [])
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertIn("sort must be title or author", lines)

    def test_cli_lent_book_line_ends_with_out(self):
        self.lend(self.dune)
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert (out)")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_cli_authors_prints_counts(self):
        code, lines = run_cli("authors")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["Austen  1", "Herbert  1", "Zed  1"])


if __name__ == "__main__":
    unittest.main()
