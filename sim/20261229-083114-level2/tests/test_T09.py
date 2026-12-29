import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def new_book(title="Dune", author="Herbert"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


class TestRatings(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_book_has_no_rating(self):
        book = new_book()
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_rating_a_book_answers_the_book(self):
        book = new_book()
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = new_book()
        rate(book["id"], 4)
        rate(book["id"], 4)
        rate(book["id"], 5)
        status, data = rate(book["id"], 4)
        self.assertEqual(data["rating"], 4.3)  # 17 / 4 = 4.25, half up
        self.assertEqual(data["ratings"], 4)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_is_400(self):
        book = new_book()
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, 6, 2.5, "3", None, True):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_min_rating_filters_books(self):
        low = new_book("A", "x")
        high = new_book("B", "y")
        new_book("C", "z")  # no rating
        rate(low["id"], 2)
        rate(high["id"], 5)
        status, data = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [high["id"]])

    def test_min_rating_paging_counts_only_the_filtered_books(self):
        ids = []
        for i in range(config.PAGE_SIZE + 2):
            ids.append(new_book("T%d" % i, "a")["id"])
            rate(ids[-1], 5)
        new_book("unrated", "a")
        status, data = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], ids[config.PAGE_SIZE:])

    def test_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for value in ("0", "6", "x", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message), value)

    def test_top_is_the_best_rated_books_by_rating_then_id(self):
        with mock.patch.object(config, "TOP_COUNT", 3):
            a, b, c, d = (new_book("T%d" % i, "a") for i in range(4))
            rate(a["id"], 4)
            rate(b["id"], 5)
            rate(c["id"], 4)
            rate(d["id"], 1)
            status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in data], [b["id"], a["id"], c["id"]])

    def test_top_without_ratings_is_empty(self):
        new_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = new_book()
        code, lines = run_cli("rate", str(book["id"]), "4")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.0" % book["id"]])

    def test_rate_failure_prints_the_message_and_returns_1(self):
        code, lines = run_cli("rate", "99", "3")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_top_without_ratings(self):
        new_book()
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no rated books"])

    def test_top_lists_the_best_books(self):
        book = new_book("Dune", "Herbert")
        rate(book["id"], 4)
        rate(book["id"], 5)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Dune, by Herbert *4.5" % book["id"]])

    def test_books_mark_rated_books_only(self):
        rated = new_book("Dune", "Herbert")
        new_book("Emma", "Austen")
        rate(rated["id"], 4)
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.0" % rated["id"])
        self.assertTrue(lines[1].endswith("Emma, by Austen"))
