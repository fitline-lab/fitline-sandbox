import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def lend(book, member_name="Ada"):
    _, member = server.dispatch("POST", "/members", {"name": member_name})
    return server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})


class TestSearchAPI(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("Emma", "Austen")
        self.kids = add("Kidnapped", "Stevenson")

    def titles(self, target):
        status, data = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(self.titles("/books?q=DUN"), ["Dune"])
        self.assertEqual(self.titles("/books?q=austen"), ["Emma"])
        self.assertEqual(self.titles("/books?q=zzz"), [])

    def test_sort_by_title_and_author_ignoring_case(self):
        self.assertEqual(self.titles("/books?sort=title"), ["Dune", "Emma", "Kidnapped"])
        self.assertEqual(self.titles("/books?sort=author"), ["Emma", "Dune", "Kidnapped"])

    def test_equal_sort_keys_keep_id_order(self):
        add("dune", "Zed")
        self.assertEqual(self.titles("/books?sort=title"), ["Dune", "dune", "Emma", "Kidnapped"])

    def test_no_sort_is_id_order(self):
        self.assertEqual(self.titles("/books"), ["Dune", "Emma", "Kidnapped"])

    def test_bad_sort_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        lend(self.dune)
        self.assertEqual(self.titles("/books?available=yes"), ["Emma", "Kidnapped"])
        self.assertEqual(self.titles("/books?available=no"), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_filters_combine(self):
        lend(self.dune)
        self.assertEqual(self.titles("/books?q=e&available=yes&sort=title"), ["Emma", "Kidnapped"])

    def test_every_book_has_available(self):
        lend(self.dune)
        _, data = server.dispatch("GET", "/books")
        flags = {b["title"]: b["available"] for b in data}
        self.assertEqual(flags, {"Dune": False, "Emma": True, "Kidnapped": True})
        status, created = server.dispatch("POST", "/books", {"title": "X", "author": "Y"})
        self.assertIs(created["available"], True)

    def test_per_page_counts_only_books_left(self):
        lend(self.dune)
        self.assertEqual(self.titles("/books?available=yes&per_page=1"), ["Emma"])
        self.assertEqual(self.titles("/books?available=yes&per_page=1&page=2"), ["Kidnapped"])

    def test_per_page_limits(self):
        for bad in ["0", "51", "abc"]:
            self.assertEqual(server.dispatch("GET", "/books?per_page=" + bad),
                             (400, {"error": "per_page must be a number from 1 to 50"}))
        self.assertEqual(len(self.titles("/books?per_page=50")), 3)

    def test_per_page_reads_the_setting_when_used(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            self.assertEqual(self.titles("/books"), ["Dune", "Emma"])

    def test_max_page_size_setting_is_read_when_used(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 2):
            self.assertEqual(server.dispatch("GET", "/books?per_page=3"),
                             (400, {"error": "per_page must be a number from 1 to 2"}))

    def test_authors_route(self):
        add("Persuasion", "austen")
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(a["author"], a["books"]) for a in data],
            [("Austen", 2), ("Herbert", 1), ("Stevenson", 1)],
        )


class TestSearchCLI(unittest.TestCase):
    def setUp(self):
        models.reset()
        add("Dune", "Herbert")
        add("Emma", "Austen")
        add("Persuasion", "Austen")

    def test_search_prints_matches(self):
        code, lines = run_cli("search", "austen")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["2  Emma, by Austen", "3  Persuasion, by Austen"])

    def test_search_joins_words_with_a_space(self):
        add("Great Expectations", "Dickens")
        code, lines = run_cli("search", "Great", "Expectations")
        self.assertEqual(lines, ["4  Great Expectations, by Dickens"])

    def test_search_with_no_match(self):
        code, lines = run_cli("search", "nothing")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_books_sort(self):
        code, lines = run_cli("books", "--sort", "author")
        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "2  Emma, by Austen",
            "3  Persuasion, by Austen",
            "1  Dune, by Herbert",
        ])

    def test_books_bad_sort(self):
        code, lines = run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_books_available_and_out_mark(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": member["id"]})
        code, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert (out)")
        self.assertEqual(lines[1], "2  Emma, by Austen")
        code, lines = run_cli("books", "--available")
        self.assertEqual(lines, ["2  Emma, by Austen", "3  Persuasion, by Austen"])

    def test_authors_command(self):
        code, lines = run_cli("authors")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["Austen  2", "Herbert  1"])

    def test_new_commands_have_help(self):
        for name in ["search", "authors"]:
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
