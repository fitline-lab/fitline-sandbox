import io
import unittest

from shelf import config, cli, models, server


def add_books(*pairs):
    """Add the (title, author) pairs as books and return their ids."""
    ids = []
    for title, author in pairs:
        _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
        ids.append(book["id"])
    return ids


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()

    def titles(self, query):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_q_matches_title_or_author_ignoring_case(self):
        add_books(("Dune", "Herbert"), ("Emma", "Austen"), ("Hard Dune", "Smith"))
        self.assertEqual(self.titles("?q=dune"), ["Dune", "Hard Dune"])
        self.assertEqual(self.titles("?q=AUST"), ["Emma"])

    def test_sort_by_title_and_author_ignoring_case(self):
        add_books(("bravo", "Zed"), ("Alpha", "mike"), ("charlie", "Adams"))
        self.assertEqual(self.titles("?sort=title"), ["Alpha", "bravo", "charlie"])
        self.assertEqual(self.titles("?sort=author"), ["charlie", "Alpha", "bravo"])

    def test_without_sort_the_order_is_by_id(self):
        add_books(("Zeta", "A"), ("Alpha", "B"))
        self.assertEqual(self.titles(""), ["Zeta", "Alpha"])

    def test_bad_sort_is_400(self):
        status, data = server.dispatch("GET", "/books?sort=year")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "sort must be title or author"})

    def test_available_yes_and_no(self):
        add_books(("Dune", "Herbert"), ("Emma", "Austen"))
        ids = add_books(("Ulysses", "Joyce"))
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": ids[0], "member_id": member["id"]})
        self.assertEqual(self.titles("?available=no"), ["Ulysses"])
        self.assertEqual(self.titles("?available=yes"), ["Dune", "Emma"])

    def test_bad_available_is_400(self):
        status, data = server.dispatch("GET", "/books?available=maybe")
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "available must be yes or no"})

    def test_filters_combine_and_paging_counts_what_is_left(self):
        add_books(("Dune", "Herbert"), ("Dune Messiah", "Herbert"), ("Emma", "Austen"),
                  ("Children of Dune", "Herbert"))
        self.assertEqual(self.titles("?q=dune&sort=title&per_page=2"),
                         ["Children of Dune", "Dune"])
        self.assertEqual(self.titles("?q=dune&sort=title&per_page=2&page=2"),
                         ["Dune Messiah"])

    def test_per_page_is_checked(self):
        add_books(*[("Book %d" % i, "A") for i in range(3)])
        self.assertEqual(len(self.titles("?per_page=1")), 1)
        self.assertEqual(len(self.titles("?per_page=50")), 3)
        for bad in ("0", "51", "many"):
            status, data = server.dispatch("GET", "/books?per_page=" + bad)
            self.assertEqual(status, 400)
            self.assertEqual(
                data,
                {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE})

    def test_per_page_uses_the_setting_when_absent(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 2
        try:
            add_books(("A", "x"), ("B", "x"), ("C", "x"))
            self.assertEqual(self.titles(""), ["A", "B"])
        finally:
            config.PAGE_SIZE = old

    def test_each_book_says_if_it_is_available(self):
        ids = add_books(("Dune", "Herbert"), ("Emma", "Austen"))
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": ids[1], "member_id": member["id"]})
        _, data = server.dispatch("GET", "/books")
        by_title = {b["title"]: b for b in data}
        self.assertIs(by_title["Dune"]["available"], True)
        self.assertIs(by_title["Emma"]["available"], False)

    def test_authors_lists_each_author_with_a_count(self):
        add_books(("Dune", "Herbert"), ("Emma", "austen"), ("Messiah", "Herbert"),
                  ("Persuasion", "Austen"))
        status, data = server.dispatch("GET", "/authors")
        self.assertEqual(status, 200)
        self.assertEqual([(a["author"], a["books"]) for a in data],
                         [("austen", 2), ("Herbert", 2)])


class TestCommandsT04(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_books_sort_and_available(self):
        models.add_book("Zeta", "A")
        models.add_book("alpha", "B")
        models.lend(1, 1)
        _, lines = run_cli("books", "--sort", "title")
        self.assertIn("alpha, by B", lines[0])
        self.assertIn("Zeta, by A", lines[1])
        self.assertTrue(lines[1].endswith(" (out)"))
        _, lines = run_cli("books", "--available")
        self.assertEqual(len(lines), 1)
        self.assertIn("alpha, by B", lines[0])

    def test_books_bad_sort_returns_1(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["books", "--sort", "year"], out), 1)
        self.assertIn("sort must be title or author", out.getvalue())

    def test_search_prints_matches_or_no_books_found(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        _, lines = run_cli("search", "HERB")
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune, by Herbert", lines[0])
        _, lines = run_cli("search", "nothing", "here")
        self.assertEqual(lines, ["no books found"])

    def test_authors_prints_name_and_count(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Messiah", "Herbert")
        models.add_book("Emma", "Austen")
        _, lines = run_cli("authors")
        self.assertEqual(lines, ["Austen  1", "Herbert  2"])

    def test_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("search", text)
        self.assertIn("authors", text)


if __name__ == "__main__":
    unittest.main()
