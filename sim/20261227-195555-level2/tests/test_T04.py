import io
import unittest

from shelf import cli, config, models, server


def add_book(title, author):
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
        self.dune = add_book("Dune", "Herbert")          # id 1
        self.emma = add_book("emma", "Austen")           # id 2
        self.anne = add_book("Anne of Green Gables", "montgomery")  # id 3
        self.beta = add_book("Beta", "austen")           # id 4
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})

    def get(self, target):
        return server.dispatch("GET", target)

    # HTTP: query values

    def test_q_matches_title_or_author_ignoring_case(self):
        status, books = self.get("/books?q=AUST")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["emma", "Beta"])

    def test_q_can_match_the_title(self):
        _, books = self.get("/books?q=dune")
        self.assertEqual(titles(books), ["Dune"])

    def test_sort_by_title_ignores_case_and_ties_go_by_id(self):
        _, books = self.get("/books?sort=title")
        self.assertEqual(titles(books), ["Anne of Green Gables", "Beta", "Dune", "emma"])

    def test_sort_by_author_ignores_case(self):
        _, books = self.get("/books?sort=author")
        self.assertEqual(titles(books), ["emma", "Beta", "Dune", "Anne of Green Gables"])

    def test_no_sort_keeps_id_order(self):
        _, books = self.get("/books")
        self.assertEqual([b["id"] for b in books], [1, 2, 3, 4])

    def test_bad_sort_is_400(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        _, free = self.get("/books?available=yes")
        self.assertEqual(titles(free), ["emma", "Anne of Green Gables", "Beta"])
        _, lent = self.get("/books?available=no")
        self.assertEqual(titles(lent), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_every_book_says_if_it_is_available(self):
        _, books = self.get("/books")
        by_title = {b["title"]: b for b in books}
        self.assertIs(by_title["Dune"]["available"], False)
        self.assertIs(by_title["emma"]["available"], True)

    def test_new_book_is_available(self):
        status, book = server.dispatch("POST", "/books", {"title": "New", "author": "X"})
        self.assertEqual(status, 201)
        self.assertIs(book["available"], True)

    def test_per_page_sets_the_page_size(self):
        _, books = self.get("/books?per_page=3")
        self.assertEqual(len(books), 3)
        _, rest = self.get("/books?per_page=3&page=2")
        self.assertEqual(titles(rest), ["Beta"])

    def test_per_page_limits(self):
        message = {"error": "per_page must be a number from %d to %d"
                   % (1, config.MAX_PAGE_SIZE)}
        for value in ("0", "51", "abc"):
            self.assertEqual(self.get("/books?per_page=" + value), (400, message))
        self.assertEqual(self.get("/books?per_page=50")[0], 200)

    def test_per_page_message_uses_the_setting(self):
        old = config.MAX_PAGE_SIZE
        config.MAX_PAGE_SIZE = 7
        try:
            status, data = self.get("/books?per_page=8")
        finally:
            config.MAX_PAGE_SIZE = old
        self.assertEqual(status, 400)
        self.assertIn("1 to 7", data["error"])

    def test_paging_counts_only_the_books_left(self):
        _, books = self.get("/books?available=yes&per_page=2")
        self.assertEqual(titles(books), ["emma", "Anne of Green Gables"])
        _, books = self.get("/books?available=yes&per_page=2&page=2")
        self.assertEqual(titles(books), ["Beta"])

    def test_query_values_combine(self):
        _, books = self.get("/books?q=austen&available=yes&sort=title")
        self.assertEqual(titles(books), ["Beta", "emma"])

    def test_authors(self):
        status, authors = self.get("/authors")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(a["author"], a["books"]) for a in authors],
            [("Austen", 2), ("Herbert", 1), ("montgomery", 1)],
        )

    def test_authors_are_one_per_name_ignoring_case(self):
        add_book("Persuasion", "AUSTEN")
        _, authors = self.get("/authors")
        self.assertEqual([a["books"] for a in authors], [3, 1, 1])

    # command line

    def test_books_sort_and_available(self):
        _, lines = run_cli("books", "--sort", "title")
        self.assertTrue(lines[0].startswith("3  Anne of Green Gables"))
        self.assertTrue(lines[-1].startswith("2  emma"))
        _, lines = run_cli("books", "--available")
        self.assertEqual([line.split("  ")[0] for line in lines], ["2", "3", "4"])

    def test_books_bad_sort(self):
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_lent_book_line_ends_with_out(self):
        _, lines = run_cli("books")
        dune = next(line for line in lines if line.startswith("1  "))
        self.assertTrue(dune.endswith(" (out)"))
        self.assertIn("Dune, by Herbert", dune)
        emma = next(line for line in lines if line.startswith("2  "))
        self.assertFalse(emma.endswith("(out)"))

    def test_search_prints_matching_books(self):
        code, lines = run_cli("search", "austen")
        self.assertEqual(code, 0)
        self.assertEqual([line.split("  ")[0] for line in lines], ["2", "4"])

    def test_search_joins_words_with_a_space(self):
        _, lines = run_cli("search", "green", "gables")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("3  Anne of Green Gables"))

    def test_search_with_no_match(self):
        code, lines = run_cli("search", "zzz")
        self.assertEqual(lines, ["no books found"])

    def test_authors_command(self):
        _, lines = run_cli("authors")
        self.assertEqual(lines, ["Austen  2", "Herbert  1", "montgomery  1"])

    def test_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("search:") for line in lines))
        self.assertTrue(any(line.strip().startswith("authors:") for line in lines))


if __name__ == "__main__":
    unittest.main()
