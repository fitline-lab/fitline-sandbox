import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def titles(books):
    return [b["title"] for b in books]


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("emma", "Austen")
        self.anna = add_book("Anna Karenina", "Tolstoy")
        self.ada = add_book("Zebra", "austen")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.emma["id"], "member_id": member["id"]})

    def get(self, target):
        return server.dispatch("GET", target)

    def set_setting(self, name, value):
        old = getattr(config, name)
        setattr(config, name, value)
        self.addCleanup(setattr, config, name, old)

    # GET /books

    def test_books_keep_id_order_by_default(self):
        status, books = self.get("/books")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["Dune", "emma", "Anna Karenina", "Zebra"])

    def test_every_book_says_if_it_is_available(self):
        _, books = self.get("/books")
        by_id = {b["id"]: b for b in books}
        self.assertIs(by_id[self.emma["id"]]["available"], False)
        self.assertIs(by_id[self.dune["id"]]["available"], True)

    def test_q_matches_title_or_author_ignoring_case(self):
        _, books = self.get("/books?q=AUSTEN")
        self.assertEqual(titles(books), ["emma", "Zebra"])
        _, books = self.get("/books?q=karen")
        self.assertEqual(titles(books), ["Anna Karenina"])

    def test_sort_by_title_ignoring_case(self):
        _, books = self.get("/books?sort=title")
        self.assertEqual(titles(books), ["Anna Karenina", "Dune", "emma", "Zebra"])

    def test_sort_by_author_ties_by_id(self):
        _, books = self.get("/books?sort=author")
        self.assertEqual(titles(books), ["emma", "Zebra", "Dune", "Anna Karenina"])

    def test_sort_must_be_title_or_author(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        _, books = self.get("/books?available=yes")
        self.assertEqual(titles(books), ["Dune", "Anna Karenina", "Zebra"])
        _, books = self.get("/books?available=no")
        self.assertEqual(titles(books), ["emma"])

    def test_available_must_be_yes_or_no(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_query_values_combine_and_paging_counts_what_is_left(self):
        self.set_setting("PAGE_SIZE", 1)
        _, books = self.get("/books?q=austen&available=yes&page=1")
        self.assertEqual(titles(books), ["Zebra"])
        _, books = self.get("/books?q=austen&available=yes&page=2")
        self.assertEqual(books, [])

    def test_per_page_overrides_page_size(self):
        _, books = self.get("/books?per_page=3")
        self.assertEqual(len(books), 3)
        _, books = self.get("/books?per_page=3&page=2")
        self.assertEqual(titles(books), ["Zebra"])

    def test_per_page_limits(self):
        message = {"error": "per_page must be a number from 1 to 50"}
        self.assertEqual(self.get("/books?per_page=0"), (400, message))
        self.assertEqual(self.get("/books?per_page=51"), (400, message))
        self.assertEqual(self.get("/books?per_page=many"), (400, message))
        self.assertEqual(self.get("/books?per_page=50")[0], 200)

    def test_per_page_limit_follows_the_setting(self):
        self.set_setting("MAX_PAGE_SIZE", 2)
        self.assertEqual(self.get("/books?per_page=3"),
                         (400, {"error": "per_page must be a number from 1 to 2"}))

    def test_new_book_is_available(self):
        status, book = server.dispatch("POST", "/books", {"title": "Ulysses", "author": "Joyce"})
        self.assertEqual(status, 201)
        self.assertIs(book["available"], True)

    # GET /authors

    def test_authors_with_counts_ignoring_case(self):
        self.assertEqual(self.get("/authors"), (200, [
            {"author": "Austen", "books": 2},
            {"author": "Herbert", "books": 1},
            {"author": "Tolstoy", "books": 1},
        ]))

    # command line

    def test_books_lent_ones_end_with_out(self):
        _, lines = run_cli("books")
        dune = [l for l in lines if "Dune" in l]
        emma = [l for l in lines if "emma" in l]
        self.assertTrue(dune and "(out)" not in dune[0])
        self.assertTrue(emma and "(out)" in emma[0])
        self.assertIn("Dune, by Herbert", dune[0])

    def test_books_sort_and_available_options(self):
        code, lines = run_cli("books", "--sort", "title")
        self.assertEqual(code, 0)
        self.assertIn("Anna Karenina", lines[0])
        code, lines = run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertFalse(any("emma" in l for l in lines))
        self.assertEqual(len(lines), 3)

    def test_books_bad_sort(self):
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual((code, lines), (1, ["sort must be title or author"]))

    def test_search_prints_matches_or_none(self):
        code, lines = run_cli("search", "Herbert")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertEqual(run_cli("search", "nothing-here"), (0, ["no books found"]))

    def test_search_joins_words(self):
        _, lines = run_cli("search", "Anna", "Karenina")
        self.assertEqual(len(lines), 1)
        self.assertIn("Anna Karenina", lines[0])

    def test_authors_command(self):
        code, lines = run_cli("authors")
        self.assertEqual(code, 0)
        self.assertEqual(lines[0], "Austen  2")
        self.assertIn("Herbert  1", lines)
        self.assertIn("Tolstoy  1", lines)

    def test_help_lists_new_commands(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("search", text)
        self.assertIn("authors", text)


if __name__ == "__main__":
    unittest.main()
