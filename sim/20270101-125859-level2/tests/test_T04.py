import io
import unittest

from shelf import cli, config, models, server


def add_books(*pairs):
    """Add (title, author) books through the API and return their ids."""
    return [server.dispatch("POST", "/books", {"title": t, "author": a})[1]["id"]
            for t, a in pairs]


def titles(data):
    return [b["title"] for b in data]


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune, self.emma, self.hobbit = add_books(
            ("Dune", "Herbert"), ("Emma", "Austen"), ("The Hobbit", "Tolkien"))

    def lend(self, book_id):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(
            server.dispatch("POST", "/loans", {"book_id": book_id, "member_id": member["id"]})[0],
            201)

    def test_book_has_available_flag(self):
        status, books = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertTrue(all(b["available"] is True for b in books))
        self.lend(self.dune)
        _, books = server.dispatch("GET", "/books")
        flags = {b["id"]: b["available"] for b in books}
        self.assertFalse(flags[self.dune])
        self.assertTrue(flags[self.emma])

    def test_q_matches_title_or_author_ignoring_case(self):
        _, data = server.dispatch("GET", "/books", None)
        self.assertEqual(len(data), 3)
        _, data = server.dispatch("GET", "/books?q=DUNE")
        self.assertEqual(titles(data), ["Dune"])
        _, data = server.dispatch("GET", "/books?q=tolk")
        self.assertEqual(titles(data), ["The Hobbit"])
        _, data = server.dispatch("GET", "/books?q=zzz")
        self.assertEqual(data, [])

    def test_sort_by_title_and_author_ignoring_case(self):
        _, data = server.dispatch("GET", "/books?sort=title")
        self.assertEqual(titles(data), ["Dune", "Emma", "The Hobbit"])
        _, data = server.dispatch("GET", "/books?sort=author")
        self.assertEqual(titles(data), ["Emma", "Dune", "The Hobbit"])

    def test_sort_ties_go_by_id(self):
        a, b = add_books(("same", "Zed"), ("SAME", "zed"))
        _, data = server.dispatch("GET", "/books?sort=title")
        self.assertEqual([x["id"] for x in data if x["id"] in (a, b)], [a, b])

    def test_bad_sort_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?sort=id"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_filter(self):
        self.lend(self.dune)
        _, data = server.dispatch("GET", "/books?available=yes")
        self.assertEqual(titles(data), ["Emma", "The Hobbit"])
        _, data = server.dispatch("GET", "/books?available=no")
        self.assertEqual(titles(data), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(server.dispatch("GET", "/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_per_page_and_paging_count_only_what_is_left(self):
        _, data = server.dispatch("GET", "/books?per_page=2")
        self.assertEqual(len(data), 2)
        _, data = server.dispatch("GET", "/books?per_page=2&page=2&sort=title")
        self.assertEqual(titles(data), ["The Hobbit"])
        _, data = server.dispatch("GET", "/books?q=e&per_page=1&page=2&sort=title")
        self.assertEqual(titles(data), ["Emma"])

    def test_per_page_limits(self):
        limit = config.MAX_PAGE_SIZE
        message = {"error": "per_page must be a number from 1 to %d" % limit}
        for bad in ("0", "%d" % (limit + 1), "many"):
            self.assertEqual(server.dispatch("GET", "/books?per_page=" + bad), (400, message))
        self.assertEqual(server.dispatch("GET", "/books?per_page=%d" % limit)[0], 200)

    def test_per_page_uses_the_setting_when_read(self):
        old = config.MAX_PAGE_SIZE
        try:
            config.MAX_PAGE_SIZE = 2
            status, _ = server.dispatch("GET", "/books?per_page=3")
            self.assertEqual(status, 400)
        finally:
            config.MAX_PAGE_SIZE = old

    def test_combined_filters(self):
        self.lend(self.hobbit)
        _, data = server.dispatch("GET", "/books?q=e&available=yes&sort=title")
        self.assertEqual(titles(data), ["Dune", "Emma"])

    def test_authors_route(self):
        add_books(("Persuasion", "austen"))
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        self.assertEqual(
            [(a["author"], a["books"]) for a in data],
            [("Austen", 1), ("austen", 1), ("Herbert", 1), ("Tolkien", 1)])

    def test_authors_route_counts_each_author(self):
        add_books(("Emma 2", "Austen"))
        _, data = server.dispatch("GET", "/authors")
        self.assertEqual({a["author"]: a["books"] for a in data}["Austen"], 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        add_books(("Dune", "Herbert"), ("Emma", "Austen"))

    def test_lent_book_line_is_marked_out(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": member["id"]})
        code, lines = run("books")
        self.assertEqual(code, 0)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertIn(" (out)", lines[0])
        self.assertIn("Emma, by Austen", lines[1])
        self.assertNotIn(" (out)", lines[1])

    def test_books_sort_and_available(self):
        _, lines = run("books", "--sort", "author")
        self.assertIn("Austen", lines[0])
        _, lines = run("books", "--sort=title")
        self.assertIn("Dune", lines[0])

    def test_books_bad_sort(self):
        code, lines = run("books", "--sort", "id")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_books_available(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": member["id"]})
        code, lines = run("books", "--available")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Emma", lines[0])

    def test_search(self):
        code, lines = run("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune", lines[0])

    def test_search_joins_words(self):
        add_books(("Big Sea", "Hughes"))
        _, lines = run("search", "Big", "Sea")
        self.assertEqual(len(lines), 1)
        self.assertIn("Big Sea", lines[0])

    def test_search_nothing_found(self):
        code, lines = run("search", "nothing-like-this")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no books found"])

    def test_authors_command(self):
        add_books(("Emma 2", "Austen"))
        code, lines = run("authors")
        self.assertEqual(code, 0)
        self.assertIn("Austen  2", lines)
        self.assertIn("Herbert  1", lines)

    def test_new_commands_have_help(self):
        for name in ("search", "authors"):
            self.assertTrue(cli.COMMANDS[name][1])
        code, lines = run()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("search:") for line in lines))
        self.assertTrue(any(line.strip().startswith("authors:") for line in lines))


if __name__ == "__main__":
    unittest.main()
