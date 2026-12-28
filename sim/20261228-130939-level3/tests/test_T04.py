import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title, author):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def list_books(target):
    status, data = server.dispatch("GET", target)
    assert status == 200, (status, data)
    return data


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.emma = add_book("emma", "Austen")
        self.zen = add_book("Zen Notes", "anon")
        self.hobbit = add_book("The Hobbit", "Tolkien")

    def ids(self, books):
        return [b["id"] for b in books]

    def test_q_matches_title_or_author_ignoring_case(self):
        self.assertEqual(self.ids(list_books("/books?q=DUNE")), [self.dune["id"]])
        self.assertEqual(self.ids(list_books("/books?q=austen")), [self.emma["id"]])
        self.assertEqual(self.ids(list_books("/books?q=zzz")), [])

    def test_sort_by_title_and_author_ignoring_case(self):
        by_title = self.ids(list_books("/books?sort=title"))
        self.assertEqual(by_title, [self.dune["id"], self.emma["id"],
                                    self.hobbit["id"], self.zen["id"]])
        by_author = self.ids(list_books("/books?sort=author"))
        self.assertEqual(by_author, [self.zen["id"], self.emma["id"],
                                     self.dune["id"], self.hobbit["id"]])

    def test_sort_ties_go_by_id(self):
        first = add_book("dune", "Someone")
        self.assertEqual(self.ids(list_books("/books?sort=title"))[:2],
                         [self.dune["id"], first["id"]])

    def test_bad_sort_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        self.assertEqual(self.ids(list_books("/books?available=no")), [self.dune["id"]])
        self.assertNotIn(self.dune["id"], self.ids(list_books("/books?available=yes")))
        self.assertEqual(len(list_books("/books?available=yes")), 3)

    def test_bad_available_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_book_has_available_flag(self):
        self.assertIs(list_books("/books")[0]["available"], True)
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        flags = {b["id"]: b["available"] for b in list_books("/books")}
        self.assertIs(flags[self.dune["id"]], False)
        self.assertIs(flags[self.emma["id"]], True)

    def test_per_page_sets_the_page_size(self):
        self.assertEqual(len(list_books("/books?per_page=2")), 2)
        self.assertEqual(self.ids(list_books("/books?per_page=2&page=2")),
                         self.ids(list_books("/books"))[2:4])

    def test_paging_counts_only_books_left_after_filtering(self):
        page = list_books("/books?q=o&per_page=1&page=2")
        self.assertEqual(len(page), 1)
        self.assertEqual(page[0]["id"], self.ids(list_books("/books?q=o"))[1])

    def test_per_page_out_of_range_is_400(self):
        message = {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        for value in ("0", "51", "abc"):
            self.assertEqual(server.dispatch("GET", "/books?per_page=" + value), (400, message))

    def test_per_page_uses_the_setting(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 3):
            self.assertEqual(server.dispatch("GET", "/books?per_page=4")[0], 400)
            self.assertEqual(server.dispatch("GET", "/books?per_page=3")[0], 200)

    def test_page_size_setting_is_read_when_used(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.assertEqual(len(list_books("/books")), 1)

    def test_authors_group_ignoring_case_by_name(self):
        add_book("Emma Again", "austen")
        self.assertEqual(server.dispatch("GET", "/authors")[0], 200)
        authors = {a["author"].lower(): a["books"] for a in list_books("/authors")}
        self.assertEqual(authors, {"anon": 1, "austen": 2, "herbert": 1, "tolkien": 1})
        names = [a["author"].lower() for a in list_books("/authors")]
        self.assertEqual(names, sorted(names))


class TestSearchSortAvailabilityCLI(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add_book("Dune", "Herbert")
        self.hobbit = add_book("The Hobbit", "Tolkien")

    def run_cli(self, *args):
        out = io.StringIO()
        code = cli.main(list(args), out)
        return code, out.getvalue().splitlines()

    def test_lent_book_line_ends_with_out_mark(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        code, lines = self.run_cli("books")
        self.assertEqual(code, 0)
        dune = next(line for line in lines if "Dune, by Herbert" in line)
        hobbit = next(line for line in lines if "The Hobbit, by Tolkien" in line)
        self.assertIn("(out)", dune)
        self.assertNotIn("(out)", hobbit)

    def test_search_prints_matches(self):
        code, lines = self.run_cli("search", "tolk")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("The Hobbit, by Tolkien", lines[0])

    def test_search_joins_words(self):
        code, lines = self.run_cli("search", "the", "hobbit")
        self.assertEqual(len(lines), 1)
        self.assertIn("The Hobbit", lines[0])

    def test_search_with_no_match(self):
        code, lines = self.run_cli("search", "nothing")
        self.assertEqual((code, lines), (0, ["no books found"]))

    def test_books_sort_and_available(self):
        _, lines = self.run_cli("books", "--sort", "author")
        self.assertIn("Herbert", lines[0])
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.dune["id"], "member_id": member["id"]})
        _, lines = self.run_cli("books", "--available")
        self.assertEqual(len(lines), 1)
        self.assertIn("The Hobbit", lines[0])

    def test_books_bad_sort(self):
        code, lines = self.run_cli("books", "--sort", "year")
        self.assertEqual((code, lines), (1, ["sort must be title or author"]))

    def test_authors_command(self):
        code, lines = self.run_cli("authors")
        self.assertEqual(code, 0)
        self.assertIn("Herbert  1", lines)
        self.assertIn("Tolkien  1", lines)

    def test_new_commands_have_help(self):
        _, lines = self.run_cli()
        self.assertTrue(any(line.strip().startswith("search:") for line in lines))
        self.assertTrue(any(line.strip().startswith("authors:") for line in lines))


if __name__ == "__main__":
    unittest.main()
