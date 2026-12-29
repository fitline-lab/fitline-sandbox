"""Book ratings: POST /books/rate, GET /books/top, min_rating, rate and top commands."""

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


class TestRatingRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_answers_the_book_with_its_average(self):
        book = add_book()
        self.assertEqual(rate(book["id"], 4)[0], 200)
        status, answer = rate(book["id"], 5)
        self.assertEqual(status, 200)
        self.assertEqual(answer["id"], book["id"])
        self.assertEqual(answer["title"], "Dune")
        self.assertEqual(answer["rating"], 4.5)
        self.assertEqual(answer["ratings"], 2)

    def test_a_book_without_ratings_has_null_rating_and_zero_count(self):
        book = add_book()
        status, answers = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertIsNone(answers[0]["rating"])
        self.assertEqual(answers[0]["ratings"], 0)
        self.assertEqual(answers[0]["id"], book["id"])

    def test_average_is_rounded_to_one_decimal_half_up(self):
        book = add_book()
        for stars in (1, 2, 2):  # 5/3 = 1.67 -> 1.7
            rate(book["id"], stars)
        _, answers = server.dispatch("GET", "/books")
        answer = answers[0]
        self.assertEqual(answer["rating"], 1.7)
        self.assertEqual(answer["ratings"], 3)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_is_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "3", True, None):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_the_message_follows_the_setting(self):
        book = add_book()
        with mock.patch.object(config, "MAX_STARS", 10):
            status, answer = rate(book["id"], 8)
            self.assertEqual(status, 200)
            self.assertEqual(rate(book["id"], 11)[0], 400)
        status, answer = rate(book["id"], 11)
        self.assertEqual(answer, {"error": "stars must be a number from 1 to 5"})


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.low = add_book("Low", "A")
        self.high = add_book("High", "B")
        add_book("Unrated", "C")
        rate(self.low["id"], 2)
        rate(self.high["id"], 5)

    def test_only_books_rated_at_least_n_are_listed(self):
        status, books = server.dispatch("GET", "/books", None)  # no filter
        self.assertEqual(len(books), 3)
        status, books = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in books], ["High"])

    def test_paging_counts_only_the_filtered_books(self):
        # High plus 20 more books rated 5: 21 books, so page 2 holds one of them.
        for i in range(config.PAGE_SIZE):
            extra = add_book("Extra %d" % i, "X")
            rate(extra["id"], 5)
        status, books = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual(status, 200)
        self.assertEqual(len(books), 1)

    def test_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message), value)


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_top_is_the_best_rated_highest_first_ties_by_id(self):
        a, b, c, d, e = (add_book("Book %d" % i) for i in range(5))
        rate(a["id"], 3)
        rate(b["id"], 5)
        rate(c["id"], 5)
        rate(d["id"], 4)
        rate(e["id"], 1)
        status, books = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in books], [b["id"], c["id"], d["id"]][:config.TOP_COUNT])

    def test_top_leaves_out_unrated_books(self):
        add_book("Unrated")
        status, books = server.dispatch("GET", "/books/top")
        self.assertEqual((status, books), (200, []))

    def test_top_count_is_read_when_used(self):
        for i in range(4):
            book = add_book("Book %d" % i)
            rate(book["id"], 5)
        with mock.patch.object(config, "TOP_COUNT", 2):
            _, books = server.dispatch("GET", "/books/top")
        self.assertEqual(len(books), 2)


class TestCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        models.add_book("Dune", "Herbert")
        code, lines = run_cli("rate", "1", "4")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book 1 rated 4.0"])
        code, lines = run_cli("rate", "1", "5")
        self.assertEqual(lines, ["book 1 rated 4.5"])

    def test_rate_failure_prints_the_message_and_returns_1(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("rate", "9", "4"), (1, ["no such book"]))
        self.assertEqual(run_cli("rate", "1", "9"),
                         (1, ["stars must be a number from 1 to 5"]))

    def test_top_prints_the_best_books_with_their_rating(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        models.rate_book(1, 4)
        models.rate_book(1, 5)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert *4.5"])

    def test_top_with_no_rated_books(self):
        models.add_book("Dune", "Herbert")
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_list_lines_end_with_the_rating_mark_only_for_rated_books(self):
        models.add_book("Dune", "Herbert")
        models.add_book("Emma", "Austen")
        models.rate_book(1, 5)
        _, lines = run_cli("books")
        self.assertIn("1  Dune, by Herbert *5.0", lines)
        emma = next(line for line in lines if line.startswith("2  Emma, by Austen"))
        self.assertNotIn(" *", emma)

    def test_help_lists_the_new_commands(self):
        out = io.StringIO()
        self.assertEqual(cli.main([], out), 2)
        text = out.getvalue()
        self.assertIn("rate:", text)
        self.assertIn("top:", text)


if __name__ == "__main__":
    unittest.main()
