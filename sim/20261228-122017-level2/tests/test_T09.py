"""Book ratings: POST /books/rate, GET /books/top, GET /books?min_rating, and the commands."""

import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add(title, author="Someone"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


def run(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestRateRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")

    def test_a_rating_answers_the_book_with_its_average(self):
        status, data = rate(self.dune["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], self.dune["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)
        status, data = rate(self.dune["id"], 5)
        self.assertEqual(data["rating"], 4.5)
        self.assertEqual(data["ratings"], 2)

    def test_the_average_is_rounded_to_one_decimal(self):
        for stars in (5, 5, 4):
            rate(self.dune["id"], stars)
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.7)

    def test_a_book_without_ratings_has_null_and_zero(self):
        _, data = server.dispatch("GET", "/books")
        self.assertIsNone(data[0]["rating"])
        self.assertEqual(data[0]["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_is_400(self):
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "3", True, None):
            self.assertEqual(rate(self.dune["id"], stars), (400, message), stars)

    def test_the_limit_comes_from_config_when_used(self):
        with mock.patch.object(config, "MAX_STARS", 3):
            self.assertEqual(
                rate(self.dune["id"], 4),
                (400, {"error": "stars must be a number from 1 to 3"}),
            )
            self.assertEqual(rate(self.dune["id"], 3)[0], 200)

    def test_whole_number_floats_are_accepted(self):
        self.assertEqual(rate(self.dune["id"], 4.0)[0], 200)


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.low = add("Low")
        self.high = add("High")
        self.plain = add("Plain")
        rate(self.low["id"], 2)
        rate(self.high["id"], 5)

    def titles(self, target):
        status, data = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_only_books_at_or_above_the_minimum(self):
        self.assertEqual(self.titles("/books?min_rating=2"), ["Low", "High"])
        self.assertEqual(self.titles("/books?min_rating=3"), ["High"])

    def test_paging_counts_only_the_filtered_books(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.assertEqual(self.titles("/books?min_rating=2&page=2"), ["High"])

    def test_bad_minimum_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "2.5", "abc"):
            self.assertEqual(
                server.dispatch("GET", "/books?min_rating=" + value),
                (400, message),
                value,
            )


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_best_rated_first_equal_ones_by_id(self):
        a, b, c = add("A"), add("B"), add("C")
        rate(a["id"], 4)
        rate(b["id"], 5)
        rate(c["id"], 4)
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["title"] for x in data], ["B", "A", "C"])

    def test_unrated_books_are_not_there(self):
        add("Plain")
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))

    def test_at_most_top_count(self):
        for i in range(5):
            rate(add("Book %d" % i)["id"], 3)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(len(data), 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.dune = add("Dune", "Herbert")
        add("Plain", "Nobody")

    def test_rate_prints_the_rating(self):
        self.assertEqual(run("rate", str(self.dune["id"]), "4"), (0, ["book %d rated 4.0" % self.dune["id"]]))
        code, lines = run("rate", str(self.dune["id"]), "5")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.5" % self.dune["id"]])

    def test_rate_failures_print_the_message_and_return_1(self):
        self.assertEqual(run("rate", "99", "3"), (1, ["no such book"]))
        self.assertEqual(
            run("rate", str(self.dune["id"]), "9"),
            (1, ["stars must be a number from 1 to 5"]),
        )
        self.assertEqual(
            run("rate", str(self.dune["id"]), "x"),
            (1, ["stars must be a number from 1 to 5"]),
        )

    def test_rated_book_lines_end_with_the_rating(self):
        run("rate", str(self.dune["id"]), "4")
        _, lines = run("books")
        dune = [l for l in lines if "Dune" in l][0]
        self.assertTrue(dune.startswith("%d  Dune, by Herbert" % self.dune["id"]))
        self.assertTrue(dune.endswith(" *4.0"))

    def test_top_prints_the_best_rated_books(self):
        self.assertEqual(run("top"), (0, ["no rated books"]))
        run("rate", str(self.dune["id"]), "4")
        code, lines = run("top")
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertTrue(lines[0].endswith(" *4.0"))

    def test_help_lists_the_new_commands(self):
        code, lines = run()
        self.assertEqual(code, 2)
        text = "\n".join(lines)
        self.assertIn("rate:", text)
        self.assertIn("top:", text)


if __name__ == "__main__":
    unittest.main()
