import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def make_book(title="Dune"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})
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
        book = make_book()
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_rating_is_the_rounded_average(self):
        book = make_book()
        rate(book["id"], 4)
        rate(book["id"], 5)
        rate(book["id"], 5)
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.5)
        self.assertEqual(data["ratings"], 4)

    def test_rating_is_rounded_to_one_decimal(self):
        book = make_book()
        for stars in (5, 5, 4):
            rate(book["id"], stars)
        _, books = server.dispatch("GET", "/books")
        self.assertEqual(books[0]["rating"], 4.7)

    def test_rate_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_rate_with_bad_stars_is_400(self):
        book = make_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, 2.5, "3", True, None):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_the_message_uses_the_setting(self):
        book = make_book()
        with mock.patch.object(config, "MAX_STARS", 3):
            status, data = rate(book["id"], 4)
        self.assertEqual(status, 400)
        self.assertEqual(data, {"error": "stars must be a number from 1 to 3"})

    def test_min_rating_filters_and_counts_paging_on_the_filtered_books(self):
        low = make_book("Low")
        high = make_book("High")
        make_book("Unrated")
        rate(low["id"], 2)
        rate(high["id"], 5)
        status, data = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [high["id"]])

    def test_min_rating_bad_value_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message))

    def test_min_rating_paging_counts_only_filtered_books(self):
        for i in range(config.PAGE_SIZE + 1):
            book = make_book("Book %d" % i)
            if i % 2 == 0:
                rate(book["id"], 4)
        seen = []
        with mock.patch.object(config, "PAGE_SIZE", 2):
            page = 1
            while True:
                _, data = server.dispatch("GET", "/books?min_rating=4&page=%d" % page)
                if not data:
                    break
                seen.extend(b["id"] for b in data)
                page += 1
        # 11 of the 21 books are rated 4 (the even ones), so six pages of 2 and one of 1
        self.assertEqual(len(seen), 11)
        self.assertEqual(len(set(seen)), 11)
        self.assertEqual(page, 7)

    def test_top_gives_the_best_rated_books_then_by_id(self):
        a = make_book("A")
        b = make_book("B")
        c = make_book("C")
        make_book("Unrated")
        rate(a["id"], 3)
        rate(b["id"], 5)
        rate(c["id"], 5)
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in data], [b["id"], c["id"], a["id"]])

    def test_top_is_at_most_top_count(self):
        for i in range(config.TOP_COUNT + 2):
            book = make_book("Book %d" % i)
            rate(book["id"], 4)
        _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(len(data), config.TOP_COUNT)

    def test_top_without_ratings_is_empty(self):
        make_book()
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = make_book()
        code, lines = run_cli("rate", str(book["id"]), "4")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.0" % book["id"]])

    def test_rate_bad_stars_prints_the_message_and_returns_1(self):
        book = make_book()
        code, lines = run_cli("rate", str(book["id"]), "9")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["stars must be a number from 1 to 5"])

    def test_rate_unknown_book_returns_1(self):
        code, lines = run_cli("rate", "42", "3")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_top_with_no_rated_books(self):
        make_book()
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_top_prints_the_best_books(self):
        book = make_book("Dune")
        rate(book["id"], 4)
        rate(book["id"], 5)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Dune, by Herbert *4.5" % book["id"]])

    def test_books_line_ends_with_the_rating_only_when_rated(self):
        rated = make_book("Dune")
        make_book("Emma")
        rate(rated["id"], 4)
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.0" % rated["id"])
        self.assertTrue(lines[1].endswith(", by Herbert"))
        self.assertNotIn("*", lines[1])


if __name__ == "__main__":
    unittest.main()
