"""Book ratings: POST /books/rate, the rating fields, min_rating, GET /books/top,
and the rate and top commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestRatingRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_answers_the_book_with_its_average(self):
        book = add_book()
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)
        rate(book["id"], 5)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.5)
        self.assertEqual(data[0]["ratings"], 2)

    def test_average_rounds_half_up_to_one_decimal(self):
        book = add_book()
        for stars in (1, 2, 2, 2):  # 7 / 4 = 1.75
            rate(book["id"], stars)
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 1.8)

        models.reset()
        book = add_book()
        for stars in (1, 2, 2, 2, 2, 2, 2, 2):  # 15 / 8 = 1.875
            rate(book["id"], stars)
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 1.9)

    def test_a_book_without_ratings_has_no_rating(self):
        add_book()
        _, data = server.dispatch("GET", "/books")
        self.assertIsNone(data[0]["rating"])
        self.assertEqual(data[0]["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, -1, 2.5, "3", True, None):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_the_maximum_comes_from_config(self):
        book = add_book()
        with mock.patch.object(config, "MAX_STARS", 3):
            self.assertEqual(rate(book["id"], 3)[0], 200)
            self.assertEqual(
                rate(book["id"], 4),
                (400, {"error": "stars must be a number from 1 to 3"}),
            )


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()

    def titles(self, query=""):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_only_books_rated_at_least_n_are_listed(self):
        low = add_book("Low")
        high = add_book("High")
        add_book("Unrated")
        rate(low["id"], 2)
        rate(high["id"], 5)
        self.assertEqual(self.titles("?min_rating=3"), ["High"])
        self.assertEqual(self.titles("?min_rating=1"), ["Low", "High"])

    def test_paging_counts_only_the_books_listed(self):
        with mock.patch.object(config, "PAGE_SIZE", 2):
            for i in range(4):
                book = add_book("Rated %d" % i)
                rate(book["id"], 5)
            add_book("Unrated")
            self.assertEqual(self.titles("?min_rating=5"), ["Rated 0", "Rated 1"])
            self.assertEqual(self.titles("?min_rating=5&page=2"), ["Rated 2", "Rated 3"])

    def test_min_rating_out_of_range_or_not_whole_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "2.5", "x"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message), value)


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_top_is_the_best_rated_books_highest_first_then_by_id(self):
        ids = {}
        for title, stars in (("A", [4]), ("B", [5]), ("C", [4]), ("D", [5, 5]), ("E", [2])):
            book = add_book(title)
            ids[title] = book["id"]
            for s in stars:
                rate(book["id"], s)
        add_book("Unrated")
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        # TOP_COUNT is 3: D (5.0) and B (5.0) by id, then A (4.0) by id.
        self.assertEqual([b["title"] for b in data], ["B", "D", "A"])
        self.assertEqual([b["rating"] for b in data], [5.0, 5.0, 4.0])

    def test_top_has_no_more_than_top_count(self):
        with mock.patch.object(config, "TOP_COUNT", 1):
            for title in ("A", "B"):
                rate(add_book(title)["id"], 3)
            _, data = server.dispatch("GET", "/books/top")
            self.assertEqual([b["title"] for b in data], ["A"])

    def test_top_is_empty_without_ratings(self):
        add_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRateCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_average(self):
        book = add_book()
        code, lines = run("rate", str(book["id"]), "4")
        self.assertEqual((code, lines), (0, ["book %d rated 4.0" % book["id"]]))
        code, lines = run("rate", str(book["id"]), "5")
        self.assertEqual((code, lines), (0, ["book %d rated 4.5" % book["id"]]))

    def test_rate_failure_prints_the_message_and_returns_1(self):
        book = add_book()
        self.assertEqual(run("rate", "99", "3"), (1, ["no such book"]))
        self.assertEqual(
            run("rate", str(book["id"]), "9"),
            (1, ["stars must be a number from 1 to 5"]),
        )
        self.assertEqual(
            run("rate", str(book["id"]), "x"),
            (1, ["stars must be a number from 1 to 5"]),
        )


class TestTopCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_top_prints_the_book_lines_with_the_rating(self):
        book = add_book("Dune", "Herbert")
        rate(book["id"], 4)
        rate(book["id"], 5)
        code, lines = run("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Dune, by Herbert *4.5" % book["id"]])

    def test_top_without_ratings_says_so(self):
        add_book()
        self.assertEqual(run("top"), (0, ["no rated books"]))


class TestBookLines(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_books_line_of_a_rated_book_ends_with_the_rating(self):
        rated = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(rated["id"], 4)
        rate(rated["id"], 5)
        _, lines = run("books")
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.5" % rated["id"])
        # The line of an unrated book has no rating mark.
        self.assertTrue(lines[1].startswith("2  Emma, by Austen"))
        self.assertNotIn(" *", lines[1])


if __name__ == "__main__":
    unittest.main()
