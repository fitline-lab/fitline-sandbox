import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def lend(book, member_id):
    server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member_id})


def titles(books):
    return [b["title"] for b in books]


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("emma", "Austen")
        self.zen = add_book("Zen Notes", "Pirsig")
        self.apple = add_book("Apple", "herbert")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.member_id = member["id"]
        lend(self.dune, self.member_id)

    def get(self, target):
        return server.dispatch("GET", target)

    # HTTP: books

    def test_books_have_an_available_flag(self):
        status, books = self.get("/books")
        self.assertEqual(status, 200)
        flags = {b["title"]: b["available"] for b in books}
        self.assertIs(flags["Dune"], False)
        self.assertIs(flags["Zen Notes"], True)

    def test_q_matches_title_or_author_ignoring_case(self):
        _, books = self.get("/books?q=HERB")
        self.assertEqual(titles(books), ["Dune", "Apple"])
        _, books = self.get("/books?q=notes")
        self.assertEqual(titles(books), ["Zen Notes"])

    def test_sort_by_title_ignoring_case(self):
        _, books = self.get("/books?sort=title")
        self.assertEqual(titles(books), ["Apple", "Dune", "emma", "Zen Notes"])

    def test_sort_by_author_ignoring_case_then_id(self):
        _, books = self.get("/books?sort=author")
        self.assertEqual(titles(books), ["emma", "Dune", "Apple", "Zen Notes"])

    def test_no_sort_keeps_id_order(self):
        _, books = self.get("/books")
        self.assertEqual([b["id"] for b in books], [1, 2, 3, 4])

    def test_bad_sort_is_400(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        _, books = self.get("/books?available=yes")
        self.assertEqual(titles(books), ["emma", "Zen Notes", "Apple"])
        _, books = self.get("/books?available=no")
        self.assertEqual(titles(books), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_values_combine(self):
        _, books = self.get("/books?q=herbert&available=yes&sort=title")
        self.assertEqual(titles(books), ["Apple"])

    def test_paging_counts_only_the_books_left(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            _, page1 = self.get("/books?available=yes&sort=title")
            _, page2 = self.get("/books?available=yes&sort=title&page=2")
        self.assertEqual(titles(page1), ["Apple", "emma"])
        self.assertEqual(titles(page2), ["Zen Notes"])

    def test_per_page(self):
        _, books = self.get("/books?per_page=3")
        self.assertEqual(len(books), 3)
        _, books = self.get("/books?per_page=3&page=2")
        self.assertEqual(titles(books), ["Apple"])

    def test_per_page_at_the_limit_is_accepted(self):
        status, _ = self.get("/books?per_page=%d" % config.MAX_PAGE_SIZE)
        self.assertEqual(status, 200)

    def test_per_page_out_of_range_or_not_a_number_is_400(self):
        message = {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        for value in ("0", "%d" % (config.MAX_PAGE_SIZE + 1), "many"):
            self.assertEqual(self.get("/books?per_page=" + value), (400, message))

    def test_per_page_uses_the_setting_when_changed(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 2):
            self.assertEqual(self.get("/books?per_page=3")[0], 400)
            self.assertEqual(self.get("/books?per_page=2")[0], 200)

    def test_post_books_still_answers_201_and_has_available(self):
        status, book = server.dispatch("POST", "/books", {"title": "Ubik", "author": "Dick"})
        self.assertEqual(status, 201)
        self.assertIs(book["available"], True)

    # HTTP: authors

    def test_authors_one_per_author_ignoring_case(self):
        status, authors = self.get("/authors")
        self.assertEqual(status, 200)
        self.assertEqual([a["author"] for a in authors], ["Austen", "Herbert", "Pirsig"])
        counts = {a["author"]: a["books"] for a in authors}
        self.assertEqual(counts["Herbert"], 2)
        self.assertEqual(counts["Pirsig"], 1)

    # Command line

    def test_books_line_of_a_lent_book_ends_with_out(self):
        _, lines = run("books")
        dune = [l for l in lines if "Dune, by Herbert" in l]
        self.assertEqual(len(dune), 1)
        self.assertTrue(dune[0].endswith(" (out)"))
        zen = [l for l in lines if "Zen Notes" in l]
        self.assertFalse(zen[0].endswith("(out)"))

    def test_books_sort_and_available(self):
        _, lines = run("books", "--sort", "title")
        self.assertIn("Apple", lines[0])
        self.assertEqual(len(lines), 4)
        _, lines = run("books", "--available")
        self.assertEqual(len(lines), 3)
        self.assertFalse(any("Dune" in l for l in lines))

    def test_books_bad_sort_prints_message_and_returns_1(self):
        code, lines = run("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_search_prints_matches(self):
        code, lines = run("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" (out)"))

    def test_search_joins_words(self):
        _, lines = run("search", "zen", "notes")
        self.assertEqual(len(lines), 1)
        self.assertIn("Zen Notes", lines[0])

    def test_search_with_no_match(self):
        code, lines = run("search", "nothing-like-this")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors_command(self):
        _, lines = run("authors")
        self.assertIn("Herbert  2", lines)
        self.assertIn("Austen  1", lines)
        self.assertEqual([l.split("  ")[0] for l in lines], ["Austen", "Herbert", "Pirsig"])

    def test_new_commands_have_help(self):
        for name in ("search", "authors"):
            self.assertTrue(cli.COMMANDS[name][1])
        code, lines = run()
        self.assertEqual(code, 2)
        self.assertTrue(any(l.strip().startswith("search:") for l in lines))
        self.assertTrue(any(l.strip().startswith("authors:") for l in lines))


if __name__ == "__main__":
    unittest.main()
