"""Search, sort and availability: GET /books query values, GET /authors, and the CLI."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def books_at(target):
    status, data = server.dispatch("GET", target)
    assert status == 200, data
    return [b["id"] for b in data]


class SearchSetup(unittest.TestCase):
    def setUp(self):
        models.reset()
        # Ids 1 to 4. Titles sorted ignoring case: children, dune, emma, zen.
        # Authors sorted ignoring case: alan watts (3), frank herbert (1, 4), jane austen (2).
        for title, author in [
            ("Dune", "Frank Herbert"),
            ("emma", "Jane Austen"),
            ("Zen Mind", "alan watts"),
            ("Children of Dune", "Frank Herbert"),
        ]:
            server.dispatch("POST", "/books", {"title": title, "author": author})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        # Book 1 (Dune) is out.
        status, _ = server.dispatch("POST", "/loans",
                                    {"book_id": 1, "member_id": member["id"]})
        assert status == 201


class TestBooksQuery(SearchSetup):
    def test_default_order_is_by_id(self):
        self.assertEqual(books_at("/books"), [1, 2, 3, 4])

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(books_at("/books?q=DUNE"), [1, 4])
        self.assertEqual(books_at("/books?q=herbert"), [1, 4])
        self.assertEqual(books_at("/books?q=austen"), [2])
        self.assertEqual(books_at("/books?q=nothing-like-this"), [])

    def test_sort_by_title_ignoring_case(self):
        self.assertEqual(books_at("/books?sort=title"), [4, 1, 2, 3])

    def test_sort_by_author_ignoring_case_then_id(self):
        self.assertEqual(books_at("/books?sort=author"), [3, 1, 4, 2])

    def test_bad_sort_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        self.assertEqual(books_at("/books?available=yes"), [2, 3, 4])
        self.assertEqual(books_at("/books?available=no"), [1])

    def test_bad_available_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_values_combine(self):
        self.assertEqual(books_at("/books?q=dune&available=yes"), [4])
        self.assertEqual(books_at("/books?q=frank&sort=title&available=no"), [1])
        self.assertEqual(books_at("/books?q=frank&sort=title"), [4, 1])

    def test_book_has_available_flag(self):
        _, data = server.dispatch("GET", "/books")
        flags = {b["id"]: b["available"] for b in data}
        self.assertIs(flags[1], False)
        self.assertIs(flags[2], True)

    def test_created_book_has_available_flag(self):
        status, book = server.dispatch("POST", "/books",
                                       {"title": "New", "author": "Someone"})
        self.assertEqual(status, 201)
        self.assertIs(book["available"], True)

    def test_returned_book_is_available_again(self):
        server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(books_at("/books?available=yes"), [1, 2, 3, 4])


class TestPaging(SearchSetup):
    def test_paging_counts_only_the_books_left(self):
        self.assertEqual(books_at("/books?q=dune&per_page=1"), [1])
        self.assertEqual(books_at("/books?q=dune&per_page=1&page=2"), [4])
        self.assertEqual(books_at("/books?available=yes&per_page=2&page=2"), [4])

    def test_per_page_overrides_page_size(self):
        self.assertEqual(books_at("/books?per_page=3"), [1, 2, 3])

    def test_default_page_size_is_read_from_config(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            self.assertEqual(books_at("/books"), [1, 2])
            self.assertEqual(books_at("/books?page=2"), [3, 4])

    def test_max_page_size_is_50(self):
        self.assertEqual(config.MAX_PAGE_SIZE, 50)
        self.assertEqual(books_at("/books?per_page=50"), [1, 2, 3, 4])

    def test_bad_per_page_is_400(self):
        message = {"error": "per_page must be a number from 1 to 50"}
        for value in ["0", "51", "abc", "-3", "1.5"]:
            self.assertEqual(server.dispatch("GET", "/books?per_page=" + value),
                             (400, message), value)

    def test_per_page_message_uses_the_setting(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 10):
            self.assertEqual(server.dispatch("GET", "/books?per_page=11"),
                             (400, {"error": "per_page must be a number from 1 to 10"}))
            self.assertEqual(books_at("/books?per_page=10"), [1, 2, 3, 4])


class TestAuthors(SearchSetup):
    def test_authors_with_counts_by_name_ignoring_case(self):
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        self.assertEqual([a["author"].casefold() for a in data],
                         ["alan watts", "frank herbert", "jane austen"])
        counts = {a["author"].casefold(): a["books"] for a in data}
        self.assertEqual(counts, {"alan watts": 1, "frank herbert": 2, "jane austen": 1})

    def test_authors_differing_in_case_are_one_author(self):
        server.dispatch("POST", "/books", {"title": "Eyes", "author": "FRANK HERBERT"})
        _, data = server.dispatch("GET", "/authors")
        counts = {a["author"].casefold(): a["books"] for a in data}
        self.assertEqual(counts["frank herbert"], 3)
        self.assertEqual(len(data), 3)


class TestCommands(SearchSetup):
    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def ids(self, lines):
        return [int(line.split()[0]) for line in lines]

    def test_books_marks_lent_books(self):
        _, lines = self.run_cli("books")
        self.assertEqual(self.ids(lines), [1, 2, 3, 4])
        self.assertTrue(lines[0].endswith(" (out)"))
        self.assertIn("Dune, by Frank Herbert", lines[0])
        self.assertFalse(lines[1].endswith(" (out)"))

    def test_books_sort_by_title_and_author(self):
        self.assertEqual(self.ids(self.run_cli("books", "--sort", "title")[1]), [4, 1, 2, 3])
        self.assertEqual(self.ids(self.run_cli("books", "--sort=author")[1]), [3, 1, 4, 2])

    def test_books_bad_sort_returns_1(self):
        code, lines = self.run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertIn("sort must be title or author", lines)

    def test_books_available_lists_books_not_lent(self):
        code, lines = self.run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual(self.ids(lines), [2, 3, 4])

    def test_search_joins_words_and_marks_lent_books(self):
        code, lines = self.run_cli("search", "Dune")
        self.assertEqual(code, 0)
        self.assertEqual(self.ids(lines), [1, 4])
        self.assertTrue(lines[0].endswith(" (out)"))

        _, lines = self.run_cli("search", "children", "of")
        self.assertEqual(self.ids(lines), [4])

    def test_search_with_no_match(self):
        code, lines = self.run_cli("search", "nothing-like-this")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors_command(self):
        code, lines = self.run_cli("authors")
        self.assertEqual(code, 0)
        self.assertIn("alan watts  1", lines)
        self.assertIn("Frank Herbert  2", lines)
        self.assertIn("Jane Austen  1", lines)
        self.assertEqual([line.lower() for line in lines],
                         ["alan watts  1", "frank herbert  2", "jane austen  1"])

    def test_help_lists_the_new_commands(self):
        _, lines = self.run_cli()
        text = "\n".join(lines)
        self.assertIn("search", text)
        self.assertIn("authors", text)
        self.assertIn("--sort", text)
        self.assertIn("--available", text)


if __name__ == "__main__":
    unittest.main()
