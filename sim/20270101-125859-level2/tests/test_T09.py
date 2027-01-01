"""Book ratings."""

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
    return code, out.getvalue()


class TestRatingFields(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_an_unrated_book_has_no_rating(self):
        book = add_book()
        _, books = server.dispatch("GET", "/books")
        listed = [b for b in books if b["id"] == book["id"]][0]
        self.assertIsNone(listed["rating"])
        self.assertEqual(listed["ratings"], 0)

    def test_rate_answers_200_and_the_book_with_its_rating(self):
        book = add_book()
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["title"], "Dune")
        self.assertEqual(data["rating"], 4)
        self.assertEqual(data["ratings"], 1)

    def test_the_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book()
        rate(book["id"], 5)
        rate(book["id"], 4)
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["rating"], 4.3)
        self.assertEqual(data["ratings"], 3)

    def test_ratings_are_per_book(self):
        first = add_book("A")
        second = add_book("B")
        rate(first["id"], 2)
        _, data = rate(second["id"], 5)
        self.assertEqual(data["rating"], 5)
        self.assertEqual(data["ratings"], 1)


class TestRateErrors(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_unknown_book_is_404_and_nothing_is_stored(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))
        self.assertEqual(models.RATINGS, [])

    def test_stars_out_of_range_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        self.assertEqual(rate(book["id"], 0), (400, message))
        self.assertEqual(rate(book["id"], 6), (400, message))

    def test_stars_must_be_a_whole_number(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        self.assertEqual(rate(book["id"], 4.5), (400, message))
        self.assertEqual(rate(book["id"], "4"), (400, message))
        self.assertEqual(rate(book["id"], True), (400, message))
        self.assertEqual(rate(book["id"], None), (400, message))

    def test_the_message_uses_the_setting(self):
        book = add_book()
        with mock.patch.object(config, "MAX_STARS", 3):
            self.assertEqual(
                rate(book["id"], 4),
                (400, {"error": "stars must be a number from 1 to 3"}))
            self.assertEqual(rate(book["id"], 3)[0], 200)


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.good = add_book("Good")
        self.okay = add_book("Okay")
        self.none = add_book("Unrated")
        rate(self.good["id"], 5)
        rate(self.okay["id"], 3)

    def titles(self, query):
        status, data = server.dispatch("GET", "/books?" + query)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_min_rating_keeps_the_books_at_or_above_it(self):
        self.assertEqual(self.titles("min_rating=3"), ["Good", "Okay"])
        self.assertEqual(self.titles("min_rating=4"), ["Good"])

    def test_unrated_books_are_never_kept(self):
        self.assertNotIn("Unrated", self.titles("min_rating=1"))

    def test_paging_counts_only_the_kept_books(self):
        with mock.patch.object(config, "PAGE_SIZE", 1):
            self.assertEqual(self.titles("min_rating=3"), ["Good"])
            self.assertEqual(self.titles("min_rating=3&page=2"), ["Okay"])
            self.assertEqual(self.titles("min_rating=3&page=3"), [])

    def test_a_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "4.5"):
            self.assertEqual(
                server.dispatch("GET", "/books?min_rating=" + value),
                (400, message), value)


class TestTop(unittest.TestCase):
    def setUp(self):
        models.reset()

    def ids(self):
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        return [b["id"] for b in data]

    def test_no_rated_books_is_an_empty_list(self):
        add_book()
        self.assertEqual(self.ids(), [])

    def test_the_best_come_first_and_equal_ones_by_id(self):
        a = add_book("A")
        b = add_book("B")
        c = add_book("C")
        d = add_book("D")
        rate(a["id"], 3)
        rate(b["id"], 5)
        rate(c["id"], 5)
        rate(d["id"], 4)
        self.assertEqual(self.ids(), [b["id"], c["id"], d["id"]])

    def test_at_most_top_count_books(self):
        for i in range(5):
            book = add_book("Book %d" % i)
            rate(book["id"], i + 1)
        self.assertEqual(len(self.ids()), config.TOP_COUNT)
        with mock.patch.object(config, "TOP_COUNT", 1):
            self.assertEqual(len(self.ids()), 1)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating_with_one_decimal(self):
        book = add_book()
        self.assertEqual(run("rate", str(book["id"]), "5"),
                         (0, "book %d rated 5.0\n" % book["id"]))
        self.assertEqual(run("rate", str(book["id"]), "4"),
                         (0, "book %d rated 4.5\n" % book["id"]))

    def test_rate_prints_the_error_and_returns_1(self):
        book = add_book()
        self.assertEqual(run("rate", "99", "3"), (1, "no such book\n"))
        self.assertEqual(run("rate", str(book["id"]), "9"),
                         (1, "stars must be a number from 1 to 5\n"))

    def test_rate_without_two_arguments_is_a_usage_error(self):
        code, text = run("rate", "1")
        self.assertEqual(code, 2)
        self.assertIn("rate", text)

    def test_a_rated_book_line_ends_with_its_rating(self):
        book = add_book("Dune", "Herbert")
        rate(book["id"], 4)
        rate(book["id"], 5)
        lines = run("books")[1].splitlines()
        self.assertTrue(lines[0].endswith(" *4.5"), lines[0])
        self.assertTrue(lines[0].startswith("%d  Dune, by Herbert" % book["id"]))

    def test_an_unrated_book_line_has_no_mark(self):
        add_book("Dune", "Herbert")
        line = run("books")[1].splitlines()[0]
        self.assertNotIn("*", line)

    def test_top_prints_the_best_books_in_the_usual_line(self):
        low = add_book("Low", "A")
        high = add_book("High", "B")
        rate(low["id"], 2)
        rate(high["id"], 5)
        lines = run("top")[1].splitlines()
        self.assertEqual(lines[0], "%d  High, by B *5.0" % high["id"])
        self.assertEqual(lines[1], "%d  Low, by A *2.0" % low["id"])

    def test_top_with_no_rated_books(self):
        add_book()
        self.assertEqual(run("top"), (0, "no rated books\n"))

    def test_the_new_commands_have_help_text(self):
        for name in ("rate", "top"):
            _, text = cli.COMMANDS[name]
            self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
