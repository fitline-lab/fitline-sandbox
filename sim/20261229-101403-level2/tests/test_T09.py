"""Book ratings: POST /books/rate, GET /books/top, GET /books?min_rating=N, and the
rate and top commands with the rating mark on book lines."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune", author="Herbert"):
    return models.add_book(title, author)


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


class TestRatingStore(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_ratings_store_is_emptied_by_reset(self):
        self.assertIn(models.RATINGS, models.STORES)
        rate(add_book().id, 4)
        models.reset()
        self.assertEqual(models.RATINGS, [])


class TestRateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_a_book_answers_the_book_with_its_rating(self):
        book = add_book()
        status, data = rate(book.id, 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book.id)
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)

    def test_an_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, config.MAX_STARS + 1, 2.5, "4", True, None):
            with self.subTest(stars=stars):
                self.assertEqual(rate(book.id, stars), (400, message))

    def test_the_rating_is_the_average_of_the_stars(self):
        book = add_book()
        rate(book.id, 4)
        status, data = rate(book.id, 5)
        self.assertEqual(data["rating"], 4.5)
        self.assertEqual(data["ratings"], 2)

    def test_the_average_is_rounded_half_up_to_one_decimal(self):
        book = add_book()
        for stars in (4, 4, 4, 5):  # 4.25
            rate(book.id, stars)
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["rating"], 4.3)

    def test_an_unrated_book_has_no_rating(self):
        add_book()
        _, books = server.dispatch("GET", "/books")
        self.assertIsNone(books[0]["rating"])
        self.assertEqual(books[0]["ratings"], 0)


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_only_books_rated_at_least_the_minimum_are_listed(self):
        low, high = add_book("Low"), add_book("High")
        rate(low.id, 2)
        rate(high.id, 5)
        status, books = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in books], [high.id])

    def test_paging_counts_only_the_books_that_pass(self):
        books = [add_book("Book %d" % i) for i in range(4)]
        rate(books[0].id, 1)
        rate(books[1].id, 5)
        rate(books[3].id, 5)
        with mock.patch.object(config, "PAGE_SIZE", 1):
            _, second = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual([b["id"] for b in second], [books[3].id])

    def test_a_minimum_outside_the_range_is_400(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for value in ("0", "6", "x", "2.5"):
            with self.subTest(value=value):
                self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message))


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_the_best_rated_books_come_highest_first_equal_ones_by_id(self):
        a, b, c, d = (add_book("Book %d" % i) for i in range(4))
        rate(a.id, 3)
        rate(b.id, 5)
        rate(c.id, 5)
        rate(d.id, 4)
        status, top = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in top], [b.id, c.id, d.id])

    def test_it_holds_at_most_top_count_books(self):
        books = [add_book("Book %d" % i) for i in range(5)]
        for book in books:
            rate(book.id, 3)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, top = server.dispatch("GET", "/books/top")
        self.assertEqual([book["id"] for book in top], [books[0].id, books[1].id])

    def test_unrated_books_are_not_in_the_top(self):
        add_book("Unrated")
        _, top = server.dispatch("GET", "/books/top")
        self.assertEqual(top, [])


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_cli(self, *argv):
        out = io.StringIO()
        code = cli.main(list(argv), out)
        return code, out.getvalue()

    def test_rate_prints_the_rating_with_one_decimal(self):
        book = add_book()
        self.assertEqual(self.run_cli("rate", str(book.id), "4"), (0, "book %d rated 4.0\n" % book.id))

    def test_rate_prints_the_message_and_returns_1_when_it_fails(self):
        add_book()
        self.assertEqual(self.run_cli("rate", "99", "3"), (1, "no such book\n"))
        message = "stars must be a number from 1 to %d\n" % config.MAX_STARS
        self.assertEqual(self.run_cli("rate", "1", "9"), (1, message))

    def test_top_prints_no_rated_books_when_there_are_none(self):
        add_book()
        self.assertEqual(self.run_cli("top"), (0, "no rated books\n"))

    def test_top_prints_the_top_books_with_their_marks(self):
        book = add_book("Dune", "Herbert")
        rate(book.id, 4)
        rate(book.id, 5)
        code, text = self.run_cli("top")
        self.assertEqual(code, 0)
        self.assertIn("%d  Dune, by Herbert *4.5\n" % book.id, text)

    def test_a_rated_book_line_ends_with_its_rating_and_an_unrated_one_does_not(self):
        rated = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(rated.id, 4)
        _, text = self.run_cli("books")
        lines = text.splitlines()
        self.assertTrue(lines[0].endswith(" *4.0"))
        self.assertIn("Emma, by Austen", lines[1])
        self.assertNotIn("*", lines[1])


if __name__ == "__main__":
    unittest.main()
