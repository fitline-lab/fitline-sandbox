"""Search, sort and availability (T04)."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def titles(books):
    return [b["title"] for b in books]


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("emma", "Austen")
        self.ash = add("Ashes", "Zed")
        self.bell = add("Bell Jar", "Plath")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch(
            "POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]}
        )

    def get(self, query):
        return server.dispatch("GET", "/books" + query)

    # HTTP: search

    def test_q_matches_title_or_author_ignoring_case(self):
        status, books = self.get("?q=AUSTEN")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["emma"])
        status, books = self.get("?q=herb")
        self.assertEqual(titles(books), ["Dune"])
        status, books = self.get("?q=ash")
        self.assertEqual(titles(books), ["Ashes"])

    def test_q_with_no_match_is_an_empty_list(self):
        self.assertEqual(self.get("?q=nothing-like-this"), (200, []))

    # HTTP: sort

    def test_sort_title_ignores_case(self):
        _, books = self.get("?sort=title")
        self.assertEqual(titles(books), ["Ashes", "Bell Jar", "Dune", "emma"])

    def test_sort_author_ignores_case(self):
        _, books = self.get("?sort=author")
        self.assertEqual(
            [b["author"] for b in books], ["Austen", "Herbert", "Plath", "Zed"]
        )

    def test_without_sort_the_order_is_by_id(self):
        _, books = self.get("")
        self.assertEqual([b["id"] for b in books], [1, 2, 3, 4])

    def test_sort_another_value_is_400(self):
        self.assertEqual(
            self.get("?sort=year"),
            (400, {"error": "sort must be title or author"}),
        )

    # HTTP: availability

    def test_every_book_has_available(self):
        _, books = self.get("")
        flags = {b["title"]: b["available"] for b in books}
        self.assertEqual(flags["Dune"], False)
        self.assertEqual(flags["Ashes"], True)

    def test_available_yes_is_books_not_lent(self):
        _, books = self.get("?available=yes")
        self.assertNotIn("Dune", titles(books))
        self.assertEqual(len(books), 3)

    def test_available_no_is_books_lent(self):
        _, books = self.get("?available=no")
        self.assertEqual(titles(books), ["Dune"])

    def test_available_another_value_is_400(self):
        self.assertEqual(
            self.get("?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    # HTTP: per_page and combinations

    def test_per_page_sets_the_page_size(self):
        _, books = self.get("?per_page=3")
        self.assertEqual(len(books), 3)
        _, books = self.get("?per_page=3&page=2")
        self.assertEqual(len(books), 1)

    def test_per_page_out_of_range_is_400(self):
        message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
        for value in ["0", "51", "abc", "-1"]:
            status, data = self.get("?per_page=" + value)
            self.assertEqual(status, 400, value)
            self.assertEqual(data, {"error": message})

    def test_per_page_limit_is_read_when_used(self):
        for i in range(60):
            add("Book %d" % i, "Many")
        with mock.patch.object(config, "MAX_PAGE_SIZE", 5):
            self.assertEqual(self.get("?per_page=6")[0], 400)
        _, books = self.get("?per_page=50")
        self.assertEqual(len(books), 50)

    def test_default_page_size_is_read_when_used(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, books = self.get("")
        self.assertEqual(len(books), 2)

    def test_paging_counts_only_the_books_left(self):
        _, books = self.get("?q=a&available=yes&per_page=1&page=2")
        # Not lent and matching "a", by id: emma (2), Ashes (3), Bell Jar (4).
        # Page 2 of one book a page is Ashes.
        self.assertEqual(titles(books), ["Ashes"])

    def test_combined_query(self):
        _, books = self.get("?q=a&sort=title&available=yes")
        self.assertEqual(titles(books), ["Ashes", "Bell Jar", "emma"])

    # HTTP: authors

    def test_authors_one_per_author_ignoring_case(self):
        add("Persuasion", "AUSTEN")
        status, authors = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        by_name = {a["author"].lower(): a["books"] for a in authors}
        self.assertEqual(by_name["austen"], 2)
        self.assertEqual(by_name["herbert"], 1)
        self.assertEqual(len(authors), 4)
        names = [a["author"].lower() for a in authors]
        self.assertEqual(names, sorted(names))

    # Command line

    def run_cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue().splitlines()

    def test_lent_book_line_ends_with_out(self):
        _, lines = self.run_cli("books")
        dune = [l for l in lines if "Dune" in l]
        self.assertEqual(len(dune), 1)
        self.assertIn(" (out)", dune[0])
        ashes = [l for l in lines if "Ashes" in l]
        self.assertNotIn("(out)", ashes[0])
        self.assertTrue(ashes[0].startswith("3  Ashes, by Zed"))

    def test_books_sort_and_available(self):
        _, lines = self.run_cli("books", "--sort", "title")
        self.assertIn("Ashes", lines[0])
        _, lines = self.run_cli("books", "--available")
        self.assertFalse(any("Dune" in l for l in lines))
        self.assertEqual(len(lines), 3)

    def test_books_bad_sort_is_1(self):
        out = io.StringIO()
        code = cli.main(["books", "--sort", "year"], out)
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue().strip(), "sort must be title or author")

    def test_search_joins_the_words(self):
        code, lines = self.run_cli("search", "Bell", "Jar")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Bell Jar, by Plath", lines[0])

    def test_search_no_match(self):
        _, lines = self.run_cli("search", "zzz")
        self.assertEqual(lines, ["no books found"])

    def test_search_marks_lent_books(self):
        _, lines = self.run_cli("search", "dune")
        self.assertIn(" (out)", lines[0])

    def test_authors_command(self):
        add("Persuasion", "Austen")
        _, lines = self.run_cli("authors")
        self.assertIn("Austen  2", lines)
        self.assertIn("Herbert  1", lines)

    def test_commands_have_help(self):
        for name in ["books", "search", "authors"]:
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
