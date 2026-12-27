import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title="Dune", author="Herbert"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


class TestRatings(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_a_book_answers_the_book(self):
        book = add_book()
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book()
        for stars in (4, 4, 5):
            rate(book["id"], stars)
        _, books = server.dispatch("GET", "/books")
        data = books[0]
        self.assertEqual(data["rating"], 4.3)
        self.assertEqual(data["ratings"], 3)

    def test_a_book_without_ratings_has_null_rating_and_zero_count(self):
        add_book()
        _, books = server.dispatch("GET", "/books")
        self.assertIsNone(books[0]["rating"])
        self.assertEqual(books[0]["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_is_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "3", True, None):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_max_stars_is_read_when_used(self):
        book = add_book()
        with mock.patch.object(config, "MAX_STARS", 10):
            self.assertEqual(rate(book["id"], 8)[0], 200)
        self.assertEqual(
            rate(book["id"], 8)[1], {"error": "stars must be a number from 1 to 5"}
        )

    def test_min_rating_keeps_only_books_rated_that_high(self):
        low = add_book("Low", "A")
        high = add_book("High", "B")
        add_book("Unrated", "C")
        rate(low["id"], 2)
        rate(high["id"], 5)
        status, books = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in books], [high["id"]])

    def test_paging_counts_only_the_books_that_pass_min_rating(self):
        books = [add_book(str(i), "X") for i in range(3)]
        rate(books[0]["id"], 1)
        rate(books[2]["id"], 1)
        with mock.patch.object(config, "PAGE_SIZE", 1):
            _, second = server.dispatch("GET", "/books?min_rating=1&page=2")
        self.assertEqual([b["id"] for b in second], [books[2]["id"]])

    def test_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message), value)

    def test_top_lists_the_best_rated_books_by_rating_then_id(self):
        first = add_book("First", "A")
        second = add_book("Second", "B")
        third = add_book("Third", "C")
        add_book("Unrated", "D")
        rate(first["id"], 3)
        rate(second["id"], 5)
        rate(third["id"], 5)
        status, top = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in top], [second["id"], third["id"], first["id"]])

    def test_top_has_top_count_books(self):
        for i in range(4):
            rate(add_book(str(i), "X")["id"], i + 1)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, top = server.dispatch("GET", "/books/top")
        self.assertEqual([b["rating"] for b in top], [4, 3])

    def test_top_is_empty_without_ratings(self):
        add_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_command_prints_the_rating(self):
        add_book()
        run_cli("rate", "1", "4")
        code, lines = run_cli("rate", "1", "5")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book 1 rated 4.5"])

    def test_rate_command_prints_the_error_and_returns_1(self):
        add_book()
        self.assertEqual(run_cli("rate", "1", "9"), (1, ["stars must be a number from 1 to 5"]))
        self.assertEqual(run_cli("rate", "7", "3"), (1, ["no such book"]))

    def test_rate_command_help_is_listed(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("rate:") for line in lines))
        self.assertTrue(any(line.strip().startswith("top:") for line in lines))

    def test_books_line_of_a_rated_book_ends_with_its_rating(self):
        add_book()
        add_book("Emma", "Austen")
        run_cli("rate", "1", "4")
        run_cli("rate", "1", "5")
        _, lines = run_cli("books")
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" *4.5"))
        self.assertNotIn(" *", lines[1])

    def test_top_command_prints_the_best_books(self):
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        run_cli("rate", "2", "3")
        _, lines = run_cli("top")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("2  Emma, by Austen"))
        self.assertTrue(lines[0].endswith(" *3.0"))

    def test_top_command_without_ratings(self):
        add_book()
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))
