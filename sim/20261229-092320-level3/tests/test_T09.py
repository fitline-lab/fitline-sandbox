"""Book ratings: the stores, the HTTP routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestRatingModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_ratings_is_a_store(self):
        self.assertIn(models.RATINGS, models.STORES)

    def test_average_is_rounded_to_one_decimal(self):
        book = add_book()
        for stars in (1, 2, 2):
            rate(book["id"], stars)
        self.assertEqual(models.book_rating(book["id"]), 1.7)

    def test_no_ratings_gives_none(self):
        book = add_book()
        self.assertIsNone(models.book_rating(book["id"]))

    def test_top_count_is_read_when_used(self):
        for title in ("A", "B", "C", "D"):
            rate(add_book(title)["id"], 5)
        with mock.patch.object(config, "TOP_COUNT", 2):
            self.assertEqual(len(models.top_books()), 2)


class TestRateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_answers_the_book_with_its_rating(self):
        book = add_book()
        status, answer = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], book["id"])
        self.assertEqual(answer["rating"], 4)
        self.assertEqual(answer["ratings"], 1)

    def test_book_objects_have_rating_and_ratings(self):
        book = add_book()
        status, listed = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertIsNone(listed[0]["rating"])
        self.assertEqual(listed[0]["ratings"], 0)
        rate(book["id"], 3)
        rate(book["id"], 4)
        _, listed = server.dispatch("GET", "/books")
        self.assertEqual(listed[0]["rating"], 3.5)
        self.assertEqual(listed[0]["ratings"], 2)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "3", True, None):
            with self.subTest(stars=stars):
                self.assertEqual(rate(book["id"], stars), (400, message))

    def test_stars_are_checked_before_the_book(self):
        self.assertEqual(rate(99, 9)[0], 400)

    def test_min_rating_keeps_books_rated_at_least_that(self):
        low = add_book("Low")
        high = add_book("High")
        add_book("Unrated")
        rate(low["id"], 2)
        rate(high["id"], 4)
        status, listed = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in listed], ["High"])

    def test_min_rating_counts_before_paging(self):
        # The first page is all unrated; the rated books are on page 2 only.
        for i in range(config.PAGE_SIZE):
            add_book("Unrated %d" % i)
        for title in ("R1", "R2", "R3"):
            rate(add_book(title)["id"], 5)
        _, listed = server.dispatch("GET", "/books?min_rating=5")
        self.assertEqual([b["title"] for b in listed], ["R1", "R2", "R3"])

    def test_min_rating_out_of_range_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "x", "2.5"):
            with self.subTest(value=value):
                self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value),
                                 (400, message))

    def test_top_gives_best_first_then_by_id(self):
        a = add_book("A")
        b = add_book("B")
        c = add_book("C")
        add_book("Unrated")
        rate(a["id"], 4)
        rate(b["id"], 5)
        rate(c["id"], 4)
        status, top = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([t["title"] for t in top], ["B", "A", "C"])

    def test_top_is_limited_to_top_count(self):
        for title in ("A", "B", "C", "D"):
            rate(add_book(title)["id"], 3)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, top = server.dispatch("GET", "/books/top")
        self.assertEqual(len(top), 2)

    def test_top_is_empty_without_ratings(self):
        add_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRateCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = add_book()
        self.assertEqual(run_cli("rate", str(book["id"]), "4")[1],
                         ["book %d rated 4.0" % book["id"]])
        code, lines = run_cli("rate", str(book["id"]), "5")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.5" % book["id"]])

    def test_rate_failure_prints_the_message_and_returns_1(self):
        self.assertEqual(run_cli("rate", "99", "3"), (1, ["no such book"]))
        self.assertEqual(run_cli("rate", "1", "9"),
                         (1, ["stars must be a number from 1 to 5"]))

    def test_rate_has_help(self):
        self.assertIn("rate", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["rate"][1])

    def test_rated_book_line_ends_with_rating(self):
        book = add_book("Dune", "Herbert")
        unrated = add_book("Emma", "Austen")
        rate(book["id"], 4)
        rate(book["id"], 5)
        _, lines = run_cli("books")
        self.assertTrue(lines[0].endswith(" *4.5"))
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.5" % book["id"])
        self.assertFalse(lines[1].endswith("*"))
        self.assertIn("Emma, by Austen", lines[1])
        self.assertNotIn("*", lines[1])
        self.assertIn(str(unrated["id"]), lines[1])


class TestTopCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_top_prints_the_best_books(self):
        a = add_book("A", "X")
        b = add_book("B", "Y")
        rate(a["id"], 3)
        rate(b["id"], 5)
        _, lines = run_cli("top")
        self.assertEqual(lines, ["%d  B, by Y *5.0" % b["id"],
                                 "%d  A, by X *3.0" % a["id"]])

    def test_top_without_ratings_says_so(self):
        add_book()
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_top_has_help(self):
        self.assertIn("top", cli.COMMANDS)
        self.assertTrue(cli.COMMANDS["top"][1])


if __name__ == "__main__":
    unittest.main()
