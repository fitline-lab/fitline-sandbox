"""Search, sort, availability and authors (T04)."""

import io
import unittest

from shelf import cli, config, models, server


def titles(books):
    return [b["title"] for b in books]


class TestT04(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = models.add_book("Dune", "Herbert")
        self.emma = models.add_book("emma", "Austen")
        self.abc = models.add_book("Atlas", "herbert")
        self.zoo = models.add_book("Zoo", "Ada Lovelace")
        self.ada = models.add_member("Ada")

    def lend(self, book):
        models.lend(book.id, self.ada.id)

    def get(self, target):
        return server.dispatch("GET", target)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    # HTTP: search

    def test_q_matches_title_or_author_ignoring_case(self):
        status, books = self.get("/books?q=HERB")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["Dune", "Atlas"])

    def test_q_with_no_match_is_empty(self):
        self.assertEqual(self.get("/books?q=nothing"), (200, []))

    # HTTP: sort

    def test_without_sort_the_order_is_by_id(self):
        _, books = self.get("/books")
        self.assertEqual(titles(books), ["Dune", "emma", "Atlas", "Zoo"])

    def test_sort_title_ignores_case(self):
        _, books = self.get("/books?sort=title")
        self.assertEqual(titles(books), ["Atlas", "Dune", "emma", "Zoo"])

    def test_sort_author_ignores_case_and_ties_go_by_id(self):
        _, books = self.get("/books?sort=author")
        # Ada Lovelace, Austen, Herbert (id 1), herbert (id 3)
        self.assertEqual(titles(books), ["Zoo", "emma", "Dune", "Atlas"])

    def test_bad_sort_is_400(self):
        self.assertEqual(
            self.get("/books?sort=year"),
            (400, {"error": "sort must be title or author"}),
        )

    # HTTP: availability

    def test_every_book_has_available(self):
        self.lend(self.dune)
        _, books = self.get("/books")
        flags = {b["title"]: b["available"] for b in books}
        self.assertEqual(flags, {"Dune": False, "emma": True, "Atlas": True, "Zoo": True})

    def test_available_yes_and_no(self):
        self.lend(self.dune)
        _, free = self.get("/books?available=yes")
        _, out = self.get("/books?available=no")
        self.assertEqual(titles(free), ["emma", "Atlas", "Zoo"])
        self.assertEqual(titles(out), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(
            self.get("/books?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    # HTTP: paging

    def test_per_page_sets_the_page_size(self):
        _, books = self.get("/books?per_page=3")
        self.assertEqual(len(books), 3)
        _, rest = self.get("/books?per_page=3&page=2")
        self.assertEqual(titles(rest), ["Zoo"])

    def test_paging_counts_only_the_books_left_by_the_filters(self):
        self.lend(self.dune)
        _, books = self.get("/books?available=yes&per_page=2&page=2")
        self.assertEqual(titles(books), ["Zoo"])
        _, books = self.get("/books?q=herbert&per_page=1&page=2")
        self.assertEqual(titles(books), ["Atlas"])

    def test_per_page_out_of_range_is_400(self):
        message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
        for value in ["0", str(config.MAX_PAGE_SIZE + 1), "many"]:
            with self.subTest(value=value):
                self.assertEqual(self.get("/books?per_page=" + value), (400, {"error": message}))

    def test_per_page_at_the_maximum_is_allowed(self):
        status, books = self.get("/books?per_page=%d" % config.MAX_PAGE_SIZE)
        self.assertEqual(status, 200)
        self.assertEqual(len(books), 4)

    # HTTP: authors

    def test_authors_group_books_by_name_ignoring_case(self):
        status, authors = self.get("/authors")
        self.assertEqual(status, 200)
        counts = {a["author"]: a["books"] for a in authors}
        self.assertEqual(len(authors), 3)
        self.assertEqual(counts["Herbert"], 2)
        self.assertEqual(counts["Austen"], 1)

    def test_authors_are_sorted_by_name_ignoring_case(self):
        _, authors = self.get("/authors")
        names = [a["author"] for a in authors]
        self.assertEqual(names, sorted(names, key=str.lower))

    # Command line

    def test_books_lent_end_with_out(self):
        self.lend(self.dune)
        _, lines = self.run_cli("books")
        dune = [l for l in lines if "Dune" in l][0]
        emma = [l for l in lines if "emma" in l][0]
        self.assertIn("(out)", dune)
        self.assertNotIn("(out)", emma)

    def test_books_sort_and_available(self):
        self.lend(self.dune)
        _, lines = self.run_cli("books", "--sort", "title")
        self.assertIn("Atlas", lines[0])
        code, lines = self.run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertFalse(any("Dune" in l for l in lines))
        self.assertEqual(len(lines), 3)

    def test_books_bad_sort_returns_1(self):
        code, lines = self.run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_search_prints_matching_books(self):
        code, lines = self.run_cli("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(any("Dune, by Herbert" in l for l in lines))
        self.assertTrue(any("Atlas, by herbert" in l for l in lines))

    def test_search_joins_words_with_a_space(self):
        _, lines = self.run_cli("search", "Ada", "Lovelace")
        self.assertEqual(len(lines), 1)
        self.assertIn("Zoo", lines[0])

    def test_search_with_no_match_says_so(self):
        _, lines = self.run_cli("search", "nothing")
        self.assertEqual(lines, ["no books found"])

    def test_authors_command_prints_name_and_count(self):
        code, lines = self.run_cli("authors")
        self.assertEqual(code, 0)
        self.assertIn("Austen  1", lines)
        self.assertTrue(any(l.startswith("Herbert  ") or l.startswith("herbert  ") for l in lines))
        self.assertEqual(len(lines), 3)


if __name__ == "__main__":
    unittest.main()
