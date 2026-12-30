"""Book ratings: the data, the routes and the command line."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author="Someone"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue()


class TestRatingData(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_store_is_emptied_by_reset(self):
        self.assertIn(models.RATINGS, models.STORES)
        book = add("Dune")
        rate(book["id"], 4)
        models.reset()
        self.assertEqual(models.RATINGS, [])

    def test_average_is_rounded_to_one_decimal(self):
        book = add("Dune")
        for stars in (4, 5, 5):
            rate(book["id"], stars)
        self.assertEqual(models.book_rating(book["id"]), (4.7, 3))

    def test_half_is_rounded_up(self):
        book = add("Dune")
        for stars in (4, 5, 4, 4):
            rate(book["id"], stars)
        self.assertEqual(models.book_rating(book["id"]), (4.3, 4))

    def test_book_without_ratings_has_none(self):
        book = add("Dune")
        self.assertEqual(models.book_rating(book["id"]), (None, 0))


class TestRateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_answers_the_book_with_its_rating(self):
        book = add("Dune")
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)

    def test_book_without_rating_has_null_rating(self):
        book = add("Dune")
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 4), (404, {"error": "no such book"}))

    def test_stars_out_of_range_is_400(self):
        book = add("Dune")
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "4", None, True):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_max_stars_setting_is_read_when_used(self):
        book = add("Dune")
        with mock.patch.object(config, "MAX_STARS", 3):
            status, data = rate(book["id"], 4)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "stars must be a number from 1 to 3"})


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.good = add("Dune")
        self.poor = add("Emma")
        add("Unrated")
        rate(self.good["id"], 5)
        rate(self.poor["id"], 2)

    def titles(self, query=""):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_only_books_at_or_above_the_minimum(self):
        self.assertEqual(self.titles("?min_rating=3"), ["Dune"])
        self.assertEqual(self.titles("?min_rating=1"), ["Dune", "Emma"])

    def test_paging_counts_only_the_filtered_books(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.assertEqual(self.titles("?min_rating=1&page=2"), ["Emma"])

    def test_bad_minimum_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(
                server.dispatch("GET", "/books?min_rating=" + value), (400, message), value
            )


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_best_rated_first_equal_ones_by_id(self):
        a, b, c, d = (add(t) for t in ("A", "B", "C", "D"))
        rate(a["id"], 4)
        rate(b["id"], 5)
        rate(c["id"], 4)
        rate(d["id"], 2)
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["title"] for x in data], ["B", "A", "C"])

    def test_unrated_books_are_left_out(self):
        add("Unrated")
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))

    def test_count_is_the_setting(self):
        for title in ("A", "B", "C", "D"):
            rate(add(title)["id"], 3)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(len(data), 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = add("Dune")
        rate(book["id"], 4)
        self.assertEqual(run("rate", str(book["id"]), "5"), (0, "book %d rated 4.5\n" % book["id"]))

    def test_rate_failure_prints_the_message_and_returns_1(self):
        add("Dune")
        self.assertEqual(run("rate", "1", "9"), (1, "stars must be a number from 1 to 5\n"))
        self.assertEqual(run("rate", "7", "3"), (1, "no such book\n"))

    def test_books_line_ends_with_rating_only_when_rated(self):
        dune = add("Dune", "Herbert")
        add("Emma", "Austen")
        rate(dune["id"], 4)
        rate(dune["id"], 5)
        _, text = run("books")
        self.assertIn("1  Dune, by Herbert *4.5\n", text)
        self.assertIn("2  Emma, by Austen\n", text)

    def test_top_lists_best_or_says_none(self):
        self.assertEqual(run("top"), (0, "no rated books\n"))
        dune = add("Dune", "Herbert")
        rate(dune["id"], 3)
        self.assertIn("1  Dune, by Herbert *3.0\n", run("top")[1])

    def test_help_lists_new_commands(self):
        code, text = run()
        self.assertEqual(code, 2)
        self.assertIn("  rate:", text)
        self.assertIn("  top:", text)


if __name__ == "__main__":
    unittest.main()
