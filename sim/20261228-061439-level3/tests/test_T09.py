import io
import re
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


class TestRatingsAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_book_has_no_rating(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_rating_a_book_answers_the_book(self):
        book = add_book()
        status, data = rate(book["id"], 5)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 5.0)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book()
        rate(book["id"], 4)
        rate(book["id"], 5)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.5)
        self.assertEqual(data[0]["ratings"], 2)

        rate(book["id"], 1)
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 3.3)
        self.assertEqual(data[0]["ratings"], 3)

    def test_rating_an_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_must_be_a_whole_number_from_1_to_max(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for bad in (0, 6, 2.5, "3", True, None):
            self.assertEqual(rate(book["id"], bad), (400, message), bad)

    def test_min_rating_gives_only_the_books_rated_that_much(self):
        low = add_book("Low", "A")
        high = add_book("High", "B")
        add_book("Unrated", "C")
        rate(low["id"], 2)
        rate(high["id"], 4)
        status, data = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [high["id"]])

    def test_min_rating_counts_for_paging(self):
        books = [add_book("B%d" % i, "X") for i in range(config.PAGE_SIZE + 1)]
        for book in books:
            rate(book["id"], 5)
        rate(books[0]["id"], 1)  # 3.0 average for the first book
        _, page = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual(page, [])
        _, first = server.dispatch("GET", "/books?min_rating=5")
        self.assertEqual(len(first), config.PAGE_SIZE)
        self.assertNotIn(books[0]["id"], [b["id"] for b in first])

    def test_min_rating_must_be_a_whole_number_from_1_to_max(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for bad in ("0", "6", "x", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + bad), (400, message), bad)

    def test_top_lists_the_best_rated_books_highest_first(self):
        first = add_book("First", "A")
        second = add_book("Second", "B")
        third = add_book("Third", "C")
        rate(first["id"], 3)
        rate(second["id"], 5)
        rate(third["id"], 5)
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [second["id"], third["id"], first["id"]])

    def test_top_has_at_most_top_count_books_and_skips_unrated(self):
        ids = [add_book("B%d" % i, "X")["id"] for i in range(config.TOP_COUNT + 2)]
        add_book("Unrated", "Y")
        for book_id in ids:
            rate(book_id, 4)
        _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(len(data), config.TOP_COUNT)
        self.assertNotIn(None, [b["rating"] for b in data])

    def test_top_is_empty_without_ratings(self):
        add_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingsCLI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = add_book()
        self.assertEqual(run_cli("rate", str(book["id"]), "4"), (0, ["book %d rated 4.0" % book["id"]]))
        code, lines = run_cli("rate", str(book["id"]), "5")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.5" % book["id"]])

    def test_rate_failure_prints_the_message_and_returns_1(self):
        book = add_book()
        self.assertEqual(run_cli("rate", str(book["id"]), "9")[0], 1)
        code, lines = run_cli("rate", str(book["id"]), "9")
        self.assertEqual(lines, ["stars must be a number from 1 to %d" % config.MAX_STARS])
        code, lines = run_cli("rate", "99", "3")
        self.assertEqual((code, lines), (1, ["no such book"]))

    def test_a_rated_book_line_ends_with_its_rating(self):
        book = add_book("Dune", "Herbert")
        rate(book["id"], 4)
        rate(book["id"], 5)
        _, lines = run_cli("books")
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertIn(" *4.5", lines[0])
        self.assertTrue(lines[0].endswith(" *4.5"))

    def test_an_unrated_book_line_has_no_rating_mark(self):
        add_book("Dune", "Herbert")
        _, lines = run_cli("books")
        self.assertIn("Dune, by Herbert", lines[0])
        self.assertIsNone(re.search(r"\*\d", lines[0]))

    def test_top_prints_the_top_books(self):
        first = add_book("First", "A")
        second = add_book("Second", "B")
        rate(first["id"], 2)
        rate(second["id"], 5)
        _, lines = run_cli("top")
        self.assertEqual(len(lines), 2)
        self.assertIn("Second, by B", lines[0])
        self.assertIn(" *5.0", lines[0])
        self.assertIn("First, by A", lines[1])

    def test_top_without_ratings(self):
        add_book()
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_top_count_limits_the_command(self):
        for i in range(3):
            rate(add_book("B%d" % i, "X")["id"], 4)
        with mock.patch.object(config, "TOP_COUNT", 1):
            _, lines = run_cli("top")
        self.assertEqual(len(lines), 1)

    def test_new_commands_are_in_the_help(self):
        _, lines = run_cli()
        text = "\n".join(lines)
        self.assertIn("rate", text)
        self.assertIn("top", text)


if __name__ == "__main__":
    unittest.main()
