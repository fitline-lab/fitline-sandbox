import io
import unittest

from shelf import cli, config, models, server


class TestRatings(unittest.TestCase):
    def setUp(self):
        models.reset()
        _, self.dune = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, self.emma = server.dispatch("POST", "/books", {"title": "Emma", "author": "Austen"})
        _, self.ubik = server.dispatch("POST", "/books", {"title": "Ubik", "author": "Dick"})

    def rate(self, book, stars):
        return server.dispatch("POST", "/books/rate", {"id": book["id"], "stars": stars})

    def test_a_new_book_has_no_rating(self):
        self.assertIsNone(self.dune["rating"])
        self.assertEqual(self.dune["ratings"], 0)

    def test_rating_is_the_rounded_average(self):
        self.assertEqual(self.rate(self.dune, 5)[0], 200)
        status, book = self.rate(self.dune, 4)
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], self.dune["id"])
        self.assertEqual(book["rating"], 4.5)
        self.assertEqual(book["ratings"], 2)
        self.rate(self.dune, 4)
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["rating"], 4.3)

    def test_unknown_book_is_404(self):
        self.assertEqual(server.dispatch("POST", "/books/rate", {"id": 99, "stars": 3}),
                         (404, {"error": "no such book"}))

    def test_bad_stars_are_400(self):
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, 6, 2.5, "3", True, None):
            self.assertEqual(self.rate(self.dune, stars), (400, message))

    def test_max_stars_is_read_when_used(self):
        old = config.MAX_STARS
        config.MAX_STARS = 10
        try:
            self.assertEqual(self.rate(self.dune, 10)[0], 200)
            status, data = self.rate(self.dune, 11)
            self.assertEqual(status, 400)
            self.assertIn("from 1 to 10", data["error"])
        finally:
            config.MAX_STARS = old

    def test_min_rating_filters_the_list_and_the_paging(self):
        self.rate(self.dune, 5)
        self.rate(self.emma, 2)
        status, books = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in books], [self.dune["id"]])

    def test_min_rating_paging_counts_only_those(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 1
        try:
            self.rate(self.emma, 4)
            self.rate(self.ubik, 5)
            _, page = server.dispatch("GET", "/books?min_rating=4&page=2")
            self.assertEqual([b["id"] for b in page], [self.ubik["id"]])
        finally:
            config.PAGE_SIZE = old

    def test_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for value in ("0", "6", "x", "2.5", "-1"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message))

    def test_top_is_highest_first_then_by_id(self):
        self.rate(self.emma, 4)
        self.rate(self.ubik, 4)
        self.rate(self.dune, 5)
        _, top = server.dispatch("GET", "/books/top")
        self.assertEqual([b["id"] for b in top], [self.dune["id"], self.emma["id"], self.ubik["id"]])

    def test_top_leaves_out_unrated_and_limits_to_top_count(self):
        old = config.TOP_COUNT
        config.TOP_COUNT = 1
        try:
            self.rate(self.emma, 2)
            _, top = server.dispatch("GET", "/books/top")
            self.assertEqual([b["id"] for b in top], [self.emma["id"]])
        finally:
            config.TOP_COUNT = old

    def test_top_is_empty_without_ratings(self):
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")

    def run_cli(self, *argv):
        out = io.StringIO()
        status = cli.main(list(argv), out)
        return status, out.getvalue()

    def test_rate_prints_the_rating(self):
        self.assertEqual(self.run_cli("rate", "1", "4"), (0, "book 1 rated 4.0\n"))
        self.assertEqual(self.run_cli("rate", "1", "5"), (0, "book 1 rated 4.5\n"))

    def test_rate_errors_return_1(self):
        self.assertEqual(self.run_cli("rate", "9", "4"), (1, "no such book\n"))
        self.assertEqual(self.run_cli("rate", "1", "7"),
                         (1, "stars must be a number from 1 to %d\n" % config.MAX_STARS))
        self.assertEqual(self.run_cli("rate", "1", "x"),
                         (1, "stars must be a number from 1 to %d\n" % config.MAX_STARS))

    def test_rated_book_line_ends_with_the_rating(self):
        models.rate_book(1, 4)
        models.rate_book(1, 5)
        _, text = self.run_cli("books")
        lines = text.splitlines()
        self.assertTrue(lines[0].endswith(" *4.5"))
        self.assertEqual(lines[0], "1  Dune, by Herbert *4.5")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_top_lists_rated_books_or_says_there_are_none(self):
        self.assertEqual(self.run_cli("top"), (0, "no rated books\n"))
        models.rate_book(2, 3)
        _, text = self.run_cli("top")
        self.assertEqual(text, "2  Emma, by Austen *3.0\n")

    def test_help_lists_the_new_commands(self):
        _, text = self.run_cli()
        self.assertIn("rate:", text)
        self.assertIn("top:", text)
