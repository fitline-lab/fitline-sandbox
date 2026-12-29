import io
import unittest
from unittest import mock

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
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("emma", "Austen")
        self.abc = add_book("Anathem", "stephenson")
        self.zen = add_book("Zen Notes", "Pirsig")
        # Dune is lent.
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})

    def get(self, target):
        return server.dispatch("GET", target)

    def test_books_have_available(self):
        status, books = self.get("/books")
        self.assertEqual(status, 200)
        by_id = {b["id"]: b for b in books}
        self.assertIs(by_id[self.dune["id"]]["available"], False)
        self.assertIs(by_id[self.emma["id"]]["available"], True)

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(titles(self.get("/books?q=DUNE")[1]), ["Dune"])
        self.assertEqual(titles(self.get("/books?q=austen")[1]), ["emma"])
        self.assertEqual(titles(self.get("/books?q=zzz")[1]), [])

    def test_sort_title_and_author_ignore_case(self):
        self.assertEqual(titles(self.get("/books?sort=title")[1]),
                         ["Anathem", "Dune", "emma", "Zen Notes"])
        # Authors: Austen, Herbert, Pirsig, stephenson.
        self.assertEqual(titles(self.get("/books?sort=author")[1]),
                         ["emma", "Dune", "Zen Notes", "Anathem"])

    def test_sort_bad_value_is_400(self):
        self.assertEqual(self.get("/books?sort=size"),
                         (400, {"error": "sort must be title or author"}))

    def test_no_sort_keeps_id_order(self):
        self.assertEqual(titles(self.get("/books")[1]), ["Dune", "emma", "Anathem", "Zen Notes"])

    def test_available_yes_and_no(self):
        self.assertEqual(titles(self.get("/books?available=yes")[1]), ["emma", "Anathem", "Zen Notes"])
        self.assertEqual(titles(self.get("/books?available=no")[1]), ["Dune"])

    def test_available_bad_value_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_filters_combine(self):
        self.assertEqual(titles(self.get("/books?available=yes&q=an")[1]), ["Anathem"])
        self.assertEqual(titles(self.get("/books?available=yes&q=an&per_page=1&page=2")[1]), [])

    def test_paging_counts_only_books_left(self):
        # Available, by title: Anathem, emma, Zen Notes. Page 2 of 2 a page is the last one.
        status, books = self.get("/books?available=yes&sort=title&per_page=2&page=2")
        self.assertEqual(status, 200)
        self.assertEqual(titles(books), ["Zen Notes"])

    def test_per_page(self):
        self.assertEqual(len(self.get("/books?per_page=3")[1]), 3)
        self.assertEqual(len(self.get("/books?per_page=3&page=2")[1]), 1)

    def test_per_page_out_of_range_is_400(self):
        message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
        for value in ("0", "51", "abc"):
            self.assertEqual(self.get("/books?per_page=" + value),
                             (400, {"error": message}))

    def test_per_page_reads_setting_at_use(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 2):
            self.assertEqual(self.get("/books?per_page=3")[0], 400)
            self.assertEqual(len(self.get("/books?per_page=2")[1]), 2)

    def test_default_page_size_still_used(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            self.assertEqual(len(self.get("/books")[1]), 2)

    def test_authors(self):
        status, authors = self.get("/authors")
        self.assertEqual(status, 200)
        counts = {a["author"]: a["books"] for a in authors}
        self.assertEqual(counts, {"Herbert": 1, "Austen": 1, "stephenson": 1, "Pirsig": 1})
        names = [a["author"].lower() for a in authors]
        self.assertEqual(names, sorted(names))

    def test_authors_with_two_books(self):
        add_book("Second", "Herbert")
        counts = {a["author"]: a["books"] for a in self.get("/authors")[1]}
        self.assertEqual(counts["Herbert"], 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": 1})

    def test_lent_book_line_ends_with_out(self):
        _, lines = run_cli("books")
        self.assertIn("1  Dune, by Herbert (out)", lines)
        self.assertIn("2  Emma, by Austen", lines)

    def test_books_sort(self):
        _, lines = run_cli("books", "--sort", "title")
        self.assertEqual([l.split("  ")[0] for l in lines], ["1", "2"])
        _, lines = run_cli("books", "--sort=author")
        self.assertTrue(lines[0].endswith("by Austen"))

    def test_books_bad_sort(self):
        code, lines = run_cli("books", "--sort", "size")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_books_available(self):
        _, lines = run_cli("books", "--available")
        self.assertEqual(lines, ["2  Emma, by Austen"])

    def test_search(self):
        code, lines = run_cli("search", "dun")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert (out)"])

    def test_search_words_joined(self):
        _, lines = run_cli("search", "Emma", "by")
        self.assertEqual(lines, ["no books found"])
        code, lines = run_cli("search", "Emma")
        self.assertIn("2  Emma, by Austen", lines)

    def test_search_no_match(self):
        code, lines = run_cli("search", "nothing-like-this")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors_command(self):
        _, lines = run_cli("authors")
        self.assertEqual(lines, ["Austen  1", "Herbert  1"])

    def test_help_lists_new_commands(self):
        _, lines = run_cli()
        text = "\n".join(lines)
        for name in ("search", "authors"):
            self.assertIn("  %s:" % name, text)


if __name__ == "__main__":
    unittest.main()
