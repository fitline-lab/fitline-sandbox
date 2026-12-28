"""Search, sort and availability for books, GET /authors, and the matching commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def lend(book, name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": name})
    server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


def titles(books):
    return [b["title"] for b in books]


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestBooksQuery(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("Emma", "Austen")
        self.rebecca = add_book("Rebecca", "du Maurier")
        self.hobbit = add_book("The Hobbit", "Tolkien")

    def get(self, target):
        return server.dispatch("GET", target)

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(titles(self.get("/books?q=DUNE")[1]), ["Dune"])
        self.assertEqual(titles(self.get("/books?q=herb")[1]), ["Dune"])
        self.assertEqual(titles(self.get("/books?q=bit")[1]), ["The Hobbit"])
        self.assertEqual(self.get("/books?q=zzz")[1], [])

    def test_sort_title_and_author_ignoring_case(self):
        self.assertEqual(titles(self.get("/books?sort=title")[1]),
                         ["Dune", "Emma", "Rebecca", "The Hobbit"])
        self.assertEqual(titles(self.get("/books?sort=author")[1]),
                         ["Emma", "Rebecca", "Dune", "The Hobbit"])

    def test_equal_sort_keys_keep_id_order(self):
        add_book("dune", "Herbert")
        self.assertEqual(titles(self.get("/books?sort=title")[1])[:3],
                         ["Dune", "dune", "Emma"])

    def test_no_sort_keeps_id_order(self):
        self.assertEqual(titles(self.get("/books")[1]),
                         ["Dune", "Emma", "Rebecca", "The Hobbit"])

    def test_bad_sort_is_400(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        lend(self.dune)
        self.assertEqual(titles(self.get("/books?available=yes")[1]),
                         ["Emma", "Rebecca", "The Hobbit"])
        self.assertEqual(titles(self.get("/books?available=no")[1]), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_queries_combine_and_paging_counts_the_rest(self):
        for i in range(3):
            add_book("Story %d" % i, "Writer")
        lend(self.emma)
        status, page = self.get("/books?q=story&available=yes&sort=title&per_page=2")
        self.assertEqual(status, 200)
        self.assertEqual(titles(page), ["Story 0", "Story 1"])
        status, page = self.get("/books?q=story&available=yes&sort=title&per_page=2&page=2")
        self.assertEqual(titles(page), ["Story 2"])

    def test_books_have_an_available_flag(self):
        lend(self.dune)
        by_title = {b["title"]: b for b in self.get("/books")[1]}
        self.assertIs(by_title["Dune"]["available"], False)
        self.assertIs(by_title["Emma"]["available"], True)
        status, created = server.dispatch("POST", "/books",
                                          {"title": "Ubik", "author": "Dick"})
        self.assertEqual(status, 201)
        self.assertIs(created["available"], True)

    def test_per_page_sets_the_page_size(self):
        status, page = self.get("/books?per_page=3")
        self.assertEqual(len(page), 3)

    def test_per_page_range_is_checked(self):
        message = {"error": "per_page must be a number from 1 to 50"}
        for value in ("0", "51", "abc", "-1"):
            self.assertEqual(self.get("/books?per_page=" + value), (400, message), value)
        self.assertEqual(self.get("/books?per_page=50")[0], 200)
        self.assertEqual(self.get("/books?per_page=1")[0], 200)

    def test_per_page_limit_is_read_from_config(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 3):
            self.assertEqual(self.get("/books?per_page=4"),
                             (400, {"error": "per_page must be a number from 1 to 3"}))

    def test_default_page_size_is_read_from_config(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            self.assertEqual(len(self.get("/books")[1]), 2)


class TestAuthors(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_one_entry_per_author_by_name_ignoring_case(self):
        add_book("Dune", "Herbert")
        add_book("Emma", "austen")
        add_book("Persuasion", "Austen")
        add_book("Ubik", "Dick")
        status, authors = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        pairs = [(a["author"], a["books"]) for a in authors]
        self.assertEqual(pairs, [("austen", 1), ("Austen", 1), ("Dick", 1), ("Herbert", 1)])

    def test_counts_books_per_author(self):
        add_book("A", "Writer")
        add_book("B", "Writer")
        status, authors = server.dispatch("GET", "/authors")
        self.assertEqual([(a["author"], a["books"]) for a in authors], [("Writer", 2)])

    def test_empty_library_has_no_authors(self):
        self.assertEqual(server.dispatch("GET", "/authors"), (200, []))


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        lend(add_book("Ubik", "Dick"))

    def test_books_marks_lent_books(self):
        _, lines = run_cli("books")
        dune = next(l for l in lines if l.startswith("1  Dune, by Herbert"))
        ubik = next(l for l in lines if l.startswith("3  Ubik, by Dick"))
        self.assertFalse(dune.endswith(" (out)"))
        self.assertTrue(ubik.endswith(" (out)"))

    def test_books_sort_and_available(self):
        _, lines = run_cli("books", "--sort", "title")
        self.assertTrue(lines[0].startswith("1  Dune"))
        self.assertTrue(lines[1].startswith("2  Emma"))
        _, lines = run_cli("books", "--sort", "author")
        self.assertTrue(lines[0].startswith("2  Emma"))
        code, lines = run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual([l.split("  ")[0] for l in lines], ["1", "2"])

    def test_books_bad_sort_returns_1(self):
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertIn("sort must be title or author", lines)

    def test_search_joins_words(self):
        add_book("Lord of the Rings", "Tolkien")
        code, lines = run_cli("search", "lord", "of")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("4  Lord of the Rings, by Tolkien"))
        self.assertEqual(len(lines), 1)

    def test_search_finds_nothing(self):
        code, lines = run_cli("search", "nothing", "here")
        self.assertEqual(code, 0)
        self.assertIn("no books found", lines)

    def test_search_marks_lent_books(self):
        _, lines = run_cli("search", "ubik")
        self.assertTrue(lines[0].endswith(" (out)"))

    def test_authors_lists_counts(self):
        code, lines = run_cli("authors")
        self.assertEqual(code, 0)
        self.assertIn("Austen  1", lines)
        self.assertIn("Herbert  1", lines)
        self.assertEqual([l.split("  ")[0] for l in lines],
                         ["Austen", "Dick", "Herbert"])

    def test_new_commands_have_help(self):
        _, lines = run_cli()
        self.assertTrue(any(l.strip().startswith("search:") for l in lines))
        self.assertTrue(any(l.strip().startswith("authors:") for l in lines))
        self.assertTrue(any(l.strip().startswith("books:") and "--sort" in l for l in lines))


if __name__ == "__main__":
    unittest.main()
