"""Book ratings: the route, the listing filter, the top list and the commands."""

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


class TestRateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_rating_answers_the_book_with_its_average(self):
        book = add_book()
        status, answer = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], book["id"])
        self.assertEqual(answer["rating"], 4.0)
        self.assertEqual(answer["ratings"], 1)
        status, answer = rate(book["id"], 5)
        self.assertEqual(answer["rating"], 4.5)
        self.assertEqual(answer["ratings"], 2)

    def test_the_average_is_rounded_to_one_decimal(self):
        book = add_book()
        for stars in (5, 5, 4):
            rate(book["id"], stars)
        _, answer = server.dispatch("GET", "/books")
        self.assertEqual(answer[0]["rating"], 4.7)

    def test_a_book_without_ratings_has_no_rating(self):
        book = add_book()
        _, listed = server.dispatch("GET", "/books")
        self.assertIsNone(listed[0]["rating"])
        self.assertEqual(listed[0]["ratings"], 0)
        self.assertEqual(listed[0]["id"], book["id"])

    def test_an_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        self.assertEqual(rate(book["id"], 0), (400, message))
        self.assertEqual(rate(book["id"], 6), (400, message))
        self.assertEqual(rate(book["id"], 2.5), (400, message))
        self.assertEqual(rate(book["id"], "4"), (400, message))
        self.assertEqual(rate(book["id"], True), (400, message))

    def test_the_stars_limit_is_read_when_used(self):
        book = add_book()
        with mock.patch.object(config, "MAX_STARS", 10):
            self.assertEqual(rate(book["id"], 9)[0], 200)
        self.assertEqual(rate(book["id"], 9)[0], 400)


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.good = add_book("Good", "A")
        self.poor = add_book("Poor", "B")
        self.unrated = add_book("Unrated", "C")
        rate(self.good["id"], 5)
        rate(self.poor["id"], 2)

    def titles(self, query=""):
        status, data = server.dispatch("GET", "/books" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_min_rating_keeps_books_at_or_above_it(self):
        self.assertEqual(self.titles("?min_rating=3"), ["Good"])
        self.assertEqual(self.titles("?min_rating=2"), ["Good", "Poor"])

    def test_min_rating_counts_before_paging(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.assertEqual(self.titles("?min_rating=1&page=2"), ["Poor"])

    def test_a_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(
                server.dispatch("GET", "/books?min_rating=" + value), (400, message)
            )


class TestTop(unittest.TestCase):
    def setUp(self):
        models.reset()

    def top_titles(self):
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_no_rated_books_is_empty(self):
        add_book("Unrated", "A")
        self.assertEqual(self.top_titles(), [])

    def test_best_first_equal_ones_by_id_and_limited_to_top_count(self):
        a = add_book("A", "x")
        b = add_book("B", "x")
        c = add_book("C", "x")
        d = add_book("D", "x")
        add_book("E", "x")
        rate(a["id"], 4)
        rate(b["id"], 5)
        rate(c["id"], 4)
        rate(d["id"], 3)
        self.assertEqual(self.top_titles(), ["B", "A", "C"])

    def test_top_count_is_read_when_used(self):
        a = add_book("A", "x")
        b = add_book("B", "x")
        rate(a["id"], 4)
        rate(b["id"], 5)
        with mock.patch.object(config, "TOP_COUNT", 1):
            self.assertEqual(self.top_titles(), ["B"])


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("rate", "1", "4"), (0, ["book 1 rated 4.0"]))
        self.assertEqual(run_cli("rate", "1", "5"), (0, ["book 1 rated 4.5"]))

    def test_rate_failures_print_the_message_and_return_1(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("rate", "9", "4"), (1, ["no such book"]))
        self.assertEqual(
            run_cli("rate", "1", "7"), (1, ["stars must be a number from 1 to 5"])
        )
        self.assertEqual(
            run_cli("rate", "1", "x"), (1, ["stars must be a number from 1 to 5"])
        )

    def test_rated_lines_end_with_the_rating(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        run_cli("rate", "1", "4")
        run_cli("rate", "1", "5")
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "1  Dune, by Herbert *4.5")
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_top_lists_the_best_books(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        run_cli("rate", "2", "5")
        self.assertEqual(run_cli("top"), (0, ["2  Emma, by Austen *5.0"]))

    def test_top_without_ratings(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_the_new_commands_have_help(self):
        code, lines = run_cli()
        self.assertEqual(code, 2)
        self.assertTrue(any(line.strip().startswith("rate:") for line in lines))
        self.assertTrue(any(line.strip().startswith("top:") for line in lines))


if __name__ == "__main__":
    unittest.main()
