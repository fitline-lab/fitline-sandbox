import io
import unittest

from shelf import cli, config, models, server


def titles(books):
    return [b["title"] for b in books]


def ids_of(lines):
    return [line.split("  ")[0] for line in lines]


class TestSearchSortAvailability(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = models.add_book("Dune", "Herbert")       # 1
        models.add_book("emma", "Austen")                    # 2
        models.add_book("Anne of Green Gables", "montgomery")  # 3
        models.add_book("Zen", "Herbert")                    # 4
        ada = models.add_member("Ada")
        models.lend(self.dune.id, ada.id)

    def get(self, target):
        return server.dispatch("GET", target)

    def test_q_matches_title_or_author_ignoring_case(self):
        status, data = self.get("/books?q=HERB")
        self.assertEqual(status, 200)
        self.assertEqual(titles(data), ["Dune", "Zen"])

    def test_q_matches_title(self):
        _, data = self.get("/books?q=green")
        self.assertEqual(titles(data), ["Anne of Green Gables"])

    def test_sort_by_title_ignores_case(self):
        _, data = self.get("/books?sort=title")
        self.assertEqual(titles(data), ["Anne of Green Gables", "Dune", "emma", "Zen"])

    def test_sort_by_author_ignores_case_then_id(self):
        _, data = self.get("/books?sort=author")
        self.assertEqual(titles(data), ["emma", "Dune", "Zen", "Anne of Green Gables"])

    def test_without_sort_the_order_is_by_id(self):
        _, data = self.get("/books")
        self.assertEqual([b["id"] for b in data], [1, 2, 3, 4])

    def test_bad_sort_is_400(self):
        self.assertEqual(self.get("/books?sort=year"),
                         (400, {"error": "sort must be title or author"}))

    def test_available_yes_and_no(self):
        _, free = self.get("/books?available=yes")
        self.assertEqual(titles(free), ["emma", "Anne of Green Gables", "Zen"])
        _, out = self.get("/books?available=no")
        self.assertEqual(titles(out), ["Dune"])

    def test_bad_available_is_400(self):
        self.assertEqual(self.get("/books?available=maybe"),
                         (400, {"error": "available must be yes or no"}))

    def test_each_book_says_if_it_is_available(self):
        _, data = self.get("/books?sort=title")
        flags = {b["title"]: b["available"] for b in data}
        self.assertEqual(flags, {"Dune": False, "emma": True,
                                 "Anne of Green Gables": True, "Zen": True})

    def test_per_page_sets_the_page_size(self):
        _, data = self.get("/books?per_page=3")
        self.assertEqual(len(data), 3)
        _, second = self.get("/books?per_page=3&page=2")
        self.assertEqual(titles(second), ["Zen"])

    def test_per_page_out_of_range_is_400(self):
        message = {"error": "per_page must be a number from 1 to %d" % config.MAX_PAGE_SIZE}
        for value in ["0", "51", "many"]:
            self.assertEqual(self.get("/books?per_page=" + value), (400, message))

    def test_paging_counts_only_the_books_left(self):
        _, data = self.get("/books?q=herbert&per_page=1&page=2")
        self.assertEqual(titles(data), ["Zen"])
        _, data = self.get("/books?available=yes&per_page=2&page=2")
        self.assertEqual(titles(data), ["Zen"])

    def test_combined_filters(self):
        _, data = self.get("/books?q=herbert&available=yes&sort=title")
        self.assertEqual(titles(data), ["Zen"])

    def test_authors_route_groups_by_name_ignoring_case(self):
        models.add_book("Other", "AUSTEN")
        status, data = self.get("/authors")
        self.assertEqual(status, 200)
        names = [a["author"].lower() for a in data]
        self.assertEqual(names, ["austen", "herbert", "montgomery"])
        counts = {a["author"].lower(): a["books"] for a in data}
        self.assertEqual(counts, {"austen": 2, "herbert": 2, "montgomery": 1})


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()
        models.add_book("Dune", "Herbert")  # 1
        models.add_book("Emma", "Austen")   # 2
        models.add_book("Zen", "Herbert")   # 3
        ada = models.add_member("Ada")
        models.lend(1, ada.id)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue().splitlines()

    def test_lent_book_line_ends_with_out(self):
        _, lines = self.run_cli("books")
        self.assertIn("1  Dune, by Herbert (out)", lines)
        self.assertIn("3  Zen, by Herbert", lines)

    def test_books_sort_by_author(self):
        code, lines = self.run_cli("books", "--sort", "author")
        self.assertEqual(code, 0)
        self.assertEqual(ids_of(lines), ["2", "1", "3"])

    def test_books_available_only(self):
        _, lines = self.run_cli("books", "--available")
        self.assertEqual(ids_of(lines), ["2", "3"])

    def test_bad_sort_prints_message_and_returns_1(self):
        code, lines = self.run_cli("books", "--sort", "year")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["sort must be title or author"])

    def test_search_prints_matches(self):
        code, lines = self.run_cli("search", "herb")
        self.assertEqual(code, 0)
        self.assertEqual(ids_of(lines), ["1", "3"])

    def test_search_with_no_match(self):
        _, lines = self.run_cli("search", "nothing", "here")
        self.assertEqual(lines, ["no books found"])

    def test_authors_prints_name_and_count(self):
        _, lines = self.run_cli("authors")
        self.assertEqual(lines, ["Austen  1", "Herbert  2"])

    def test_help_lists_new_commands(self):
        code, lines = self.run_cli()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        for name in ["search", "authors"]:
            self.assertIn("  %s:" % name, text)


if __name__ == "__main__":
    unittest.main()
