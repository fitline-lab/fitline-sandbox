import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def titles(data):
    return [b["title"] for b in data]


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        self.emma = add("Emma", "austen")
        self.anne = add("Anne of Green Gables", "Montgomery")
        self.hobbit = add("The Hobbit", "Tolkien")
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": self.emma["id"], "member_id": member["id"]})

    def get(self, target):
        return server.dispatch("GET", target)

    def test_q_matches_title_or_author_ignoring_case(self):
        status, data = self.get("/books?q=DUNE")
        self.assertEqual(status, 200)
        self.assertEqual(titles(data), ["Dune"])
        status, data = self.get("/books?q=AUSTEN")
        self.assertEqual(titles(data), ["Emma"])

    def test_sort_by_title_ignores_case(self):
        _, data = self.get("/books?sort=title")
        self.assertEqual(titles(data), ["Anne of Green Gables", "Dune", "Emma", "The Hobbit"])

    def test_sort_by_author_ignores_case(self):
        _, data = self.get("/books?sort=author")
        self.assertEqual([b["author"] for b in data], ["austen", "Herbert", "Montgomery", "Tolkien"])

    def test_sort_equal_values_go_by_id(self):
        add("Dune", "Frank Herbert")
        _, data = self.get("/books?sort=title")
        dunes = [b["id"] for b in data if b["title"] == "Dune"]
        self.assertEqual(dunes, sorted(dunes))

    def test_bad_sort_is_400(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_filters(self):
        _, data = self.get("/books?available=yes")
        self.assertNotIn("Emma", titles(data))
        self.assertEqual(len(data), 3)
        _, data = self.get("/books?available=no")
        self.assertEqual(titles(data), ["Emma"])

    def test_bad_available_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_every_book_has_available(self):
        _, data = self.get("/books")
        flags = {b["title"]: b["available"] for b in data}
        self.assertEqual(flags["Emma"], False)
        self.assertEqual(flags["Dune"], True)

    def test_filters_combine(self):
        _, data = self.get("/books?q=o&sort=title&available=yes")
        self.assertEqual(titles(data), ["Anne of Green Gables", "The Hobbit"])

    def test_paging_counts_only_the_books_left(self):
        _, data = self.get("/books?available=yes&per_page=2")
        self.assertEqual(titles(data), ["Dune", "Anne of Green Gables"])
        _, data = self.get("/books?available=yes&per_page=2&page=2")
        self.assertEqual(titles(data), ["The Hobbit"])

    def test_per_page_limits(self):
        for n in (1, config.MAX_PAGE_SIZE):
            status, _ = self.get("/books?per_page=%d" % n)
            self.assertEqual(status, 200)
        message = "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE
        for bad in ("0", "51", "many"):
            self.assertEqual(self.get("/books?per_page=" + bad),
                             (400, {"error": message}))

    def test_per_page_reads_the_setting_when_used(self):
        with mock.patch.object(config, "MAX_PAGE_SIZE", 3):
            self.assertEqual(self.get("/books?per_page=4")[0], 400)
        with mock.patch.object(config, "PAGE_SIZE", 1):
            _, data = self.get("/books")
            self.assertEqual(len(data), 1)

    def test_authors_one_per_author_ignoring_case(self):
        add("Persuasion", "Austen")
        status, data = self.get("/authors")
        self.assertEqual(status, 200)
        counts = {a["author"].lower(): a["books"] for a in data}
        self.assertEqual(counts["austen"], 2)
        self.assertEqual(counts["herbert"], 1)
        self.assertEqual(len(data), 4)
        self.assertEqual([a["author"].lower() for a in data],
                         sorted(a["author"].lower() for a in data))


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        models.add_book("Persuasion", "austen")
        member = models.add_member("Ada")
        models.lend(2, member.id)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_lent_book_line_ends_with_out(self):
        _, lines = self.run_cli("books")
        self.assertTrue(lines[1].endswith(" (out)"))
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertNotIn("(out)", lines[0])

    def test_books_sort_by_author(self):
        code, lines = self.run_cli("books", "--sort", "author")
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("2  Emma"))
        self.assertTrue(lines[2].startswith("1  Dune"))
        self.assertEqual(len(lines), 3)

    def test_books_sort_by_title(self):
        _, lines = self.run_cli("books", "--sort", "title")
        self.assertTrue(lines[0].startswith("1  Dune"))
        self.assertTrue(lines[1].startswith("2  Emma"))

    def test_books_bad_sort(self):
        code, lines = self.run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_books_available(self):
        code, lines = self.run_cli("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(not l.endswith("(out)") for l in lines))

    def test_search_joins_words(self):
        code, lines = self.run_cli("search", "Persuasion")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Persuasion", lines[0])
        _, lines = self.run_cli("search", "Herbert")
        self.assertIn("Dune", lines[0])

    def test_search_finds_nothing(self):
        _, lines = self.run_cli("search", "zebra")
        self.assertEqual(lines, ["no books found"])

    def test_search_marks_lent_books(self):
        _, lines = self.run_cli("search", "Emma")
        self.assertTrue(lines[0].endswith(" (out)"))

    def test_authors_lines(self):
        code, lines = self.run_cli("authors")
        self.assertEqual(code, 0)
        self.assertIn("Herbert  1", lines)
        self.assertIn("Austen  2", lines)

    def test_help_lists_new_commands(self):
        _, lines = self.run_cli()
        text = "\n".join(lines)
        self.assertIn("search", text)
        self.assertIn("authors", text)


if __name__ == "__main__":
    unittest.main()
