"""Search, sort and availability: GET /books, GET /authors and the commands."""

import io
import unittest

from shelf import cli, config, models, server


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


class TestT04Api(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("Emma", "Austen")
        self.dracula = add_book("Dracula", "Stoker")

    def titles(self, query=""):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(self.titles("?q=dun"), ["Dune"])
        self.assertEqual(self.titles("?q=AUSTEN"), ["Emma"])
        self.assertEqual(self.titles("?q=zzz"), [])

    def test_sort_by_title_and_author_ignoring_case(self):
        add_book("apple", "zed")
        self.assertEqual(self.titles("?sort=title")[:3], ["apple", "Dracula", "Dune"])
        self.assertEqual(self.titles("?sort=author"), ["Emma", "Dune", "Dracula", "apple"])

    def test_sort_ties_are_by_id(self):
        add_book("Same", "Zed")
        add_book("same", "Yak")
        self.assertEqual(self.titles("?sort=title")[:2], ["Dracula", "Dune"])
        titles = self.titles("?sort=title")
        self.assertEqual(titles[-2:], ["Same", "same"])

    def test_bad_sort_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/books?sort=id"),
            (400, {"error": "sort must be title or author"}),
        )

    def test_available_filters(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        self.assertEqual(self.titles("?available=yes"), ["Emma", "Dracula"])
        self.assertEqual(self.titles("?available=no"), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(
            server.dispatch("GET", "/books?available=maybe"),
            (400, {"error": "available must be yes or no"}),
        )

    def test_every_book_has_available(self):
        _, data = server.dispatch("GET", "/books")
        self.assertTrue(all(b["available"] is True for b in data))

    def test_per_page_and_paging_count_only_what_is_left(self):
        for i in range(10):
            add_book("Filler %d" % i, "Nobody")
        self.assertEqual(self.titles("?per_page=2"), ["Dune", "Emma"])
        self.assertEqual(self.titles("?per_page=2&page=2"), ["Dracula", "Filler 0"])
        self.assertEqual(self.titles("?q=filler&per_page=4&page=3"), ["Filler 8", "Filler 9"])

    def test_per_page_limits(self):
        self.assertEqual(
            server.dispatch("GET", "/books?per_page=0"),
            (400, {"error": "per_page must be a number from 1 to 50"}),
        )
        self.assertEqual(server.dispatch("GET", "/books?per_page=51")[0], 400)
        self.assertEqual(server.dispatch("GET", "/books?per_page=abc")[0], 400)
        self.assertEqual(server.dispatch("GET", "/books?per_page=50")[0], 200)

    def test_per_page_reads_the_setting_when_used(self):
        old = config.MAX_PAGE_SIZE
        try:
            config.MAX_PAGE_SIZE = 3
            self.assertEqual(
                server.dispatch("GET", "/books?per_page=4"),
                (400, {"error": "per_page must be a number from 1 to 3"}),
            )
        finally:
            config.MAX_PAGE_SIZE = old

    def test_authors(self):
        add_book("Persuasion", "austen")
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        pairs = [(a["author"], a["books"]) for a in data]
        self.assertEqual(pairs, [("Austen", 1), ("austen", 1), ("Herbert", 1), ("Stoker", 1)])

    def test_authors_counts_books(self):
        add_book("Dune Messiah", "Herbert")
        _, data = server.dispatch("GET", "/authors")
        self.assertIn(("Herbert", 2), [(a["author"], a["books"]) for a in data])


class TestT04Cli(unittest.TestCase):
    def setUp(self):
        models.reset()
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": member["id"]})

    def test_lent_book_line_ends_with_out(self):
        _, lines = run("books")
        self.assertIn("1  Dune, by Herbert (out)", lines)
        self.assertIn("2  Emma, by Austen", lines)

    def test_books_sort_and_available(self):
        _, lines = run("books", "--sort", "author")
        self.assertEqual(lines[0], "2  Emma, by Austen")
        code, lines = run("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  Emma, by Austen"])

    def test_books_bad_sort(self):
        code, lines = run("books", "--sort", "id")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_search(self):
        _, lines = run("search", "dun")
        self.assertEqual(lines, ["1  Dune, by Herbert (out)"])
        code, lines = run("search", "nothing", "here")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors(self):
        code, lines = run("authors")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["Austen  1", "Herbert  1"])

    def test_help_lists_new_commands(self):
        code, lines = run()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("search", text)
        self.assertIn("authors", text)


if __name__ == "__main__":
    unittest.main()
