import io
import unittest
from unittest import mock

from shelf import config, models, server
from shelf.cli import main


def run(*argv):
    out = io.StringIO()
    code = main(list(argv), out)
    return code, out.getvalue().splitlines()


def add(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("Emma", "Austen")
        self.kids = add("Hobbit", "Tolkien")
        self.herb = add("Herbal Tea", "Anon")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.emma["id"], "member_id": member["id"]})

    def titles(self, query):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200, data)
        return [b["title"] for b in data]

    # HTTP: available

    def test_books_say_if_they_are_available(self):
        _, data = server.dispatch("GET", "/books")
        by_id = {b["id"]: b for b in data}
        self.assertIs(by_id[self.emma["id"]]["available"], False)
        self.assertIs(by_id[self.dune["id"]]["available"], True)

    def test_new_book_is_available(self):
        status, data = server.dispatch("POST", "/books", {"title": "X", "author": "Y"})
        self.assertEqual(status, 201)
        self.assertIs(data["available"], True)

    def test_available_yes_and_no(self):
        self.assertEqual(self.titles("?available=yes"), ["Dune", "Hobbit", "Herbal Tea"])
        self.assertEqual(self.titles("?available=no"), ["Emma"])

    def test_available_other_value_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/books?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    # HTTP: q

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(self.titles("?q=HERB"), ["Dune", "Herbal Tea"])
        self.assertEqual(self.titles("?q=tolk"), ["Hobbit"])

    # HTTP: sort

    def test_sort_by_title_ignoring_case(self):
        self.assertEqual(self.titles("?sort=title"), ["Dune", "Emma", "Herbal Tea", "Hobbit"])

    def test_sort_by_author_ties_by_id(self):
        add("zeta", "anon")  # same author as Herbal Tea, later id
        self.assertEqual(
            self.titles("?sort=author"),
            ["Herbal Tea", "zeta", "Emma", "Dune", "Hobbit"],
        )

    def test_no_sort_keeps_id_order(self):
        self.assertEqual(self.titles(""), ["Dune", "Emma", "Hobbit", "Herbal Tea"])

    def test_sort_other_value_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/books?sort=year"),
            (400, {"error": "sort must be title or author"}),
        )

    # HTTP: per_page and paging

    def test_per_page_sets_the_page_size(self):
        self.assertEqual(self.titles("?per_page=3"), ["Dune", "Emma", "Hobbit"])
        self.assertEqual(self.titles("?per_page=3&page=2"), ["Herbal Tea"])

    def test_default_page_size_is_read_from_config(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            self.assertEqual(self.titles(""), ["Dune", "Emma"])
            self.assertEqual(self.titles("?page=2"), ["Hobbit", "Herbal Tea"])

    def test_paging_counts_only_the_books_left(self):
        self.assertEqual(self.titles("?q=herb&per_page=1&page=2"), ["Herbal Tea"])
        self.assertEqual(self.titles("?available=yes&per_page=2&page=2"), ["Herbal Tea"])

    def test_per_page_out_of_range_or_not_a_number_is_400(self):
        message = {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        for value in ("0", "51", "abc"):
            self.assertEqual(server.dispatch("GET", "/books?per_page=" + value), (400, message))

    def test_per_page_max_is_allowed(self):
        self.assertEqual(len(self.titles("?per_page=50")), 4)

    # HTTP: authors

    def test_authors_with_counts_by_name_ignoring_case(self):
        add("Other", "austen")
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(a["author"], a["books"]) for a in data],
            [("Anon", 1), ("Austen", 2), ("Herbert", 1), ("Tolkien", 1)],
        )

    # Command line

    def test_search_prints_matching_books(self):
        code, lines = run("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertIn("Herbal Tea, by Anon", lines[1])

    def test_search_joins_words_with_a_space(self):
        code, lines = run("search", "Herbal", "Tea")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Herbal Tea", lines[0])

    def test_search_with_no_match(self):
        self.assertEqual(run("search", "nothing-like-this"), (0, ["no books found"]))

    def test_a_lent_book_line_is_marked_out(self):
        _, lines = run("books")
        emma = [line for line in lines if "Emma" in line]
        self.assertEqual(len(emma), 1)
        self.assertIn("(out)", emma[0])
        dune = [line for line in lines if "Dune" in line]
        self.assertNotIn("(out)", dune[0])

    def test_books_sort_and_available(self):
        _, lines = run("books", "--sort", "title")
        self.assertIn("Dune", lines[0])
        self.assertIn("Emma", lines[1])
        _, lines = run("books", "--available")
        self.assertFalse(any("Emma" in line for line in lines))
        self.assertEqual(len(lines), 3)

    def test_books_bad_sort_is_an_error(self):
        self.assertEqual(
            run("books", "--sort", "year"),
            (1, ["sort must be title or author"]),
        )

    def test_authors_command(self):
        code, lines = run("authors")
        self.assertEqual(code, 0)
        self.assertIn("Austen  1", lines)
        self.assertIn("Herbert  1", lines)
        self.assertEqual(lines[0].split("  ")[0], "Anon")

    def test_commands_have_help_text(self):
        code, lines = run()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("search:") for line in lines))
        self.assertTrue(any(line.strip().startswith("authors:") for line in lines))


if __name__ == "__main__":
    unittest.main()
