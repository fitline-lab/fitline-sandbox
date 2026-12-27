import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title="Dune", author="Herbert"):
    return server.dispatch("POST", "/books", {"title": title, "author": author})[1]


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


class TestRatingRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_a_book_answers_the_book_with_its_rating(self):
        book = add_book()
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book()
        rate(book["id"], 4)
        rate(book["id"], 5)
        _, data = rate(book["id"], 5)
        self.assertEqual(data["rating"], 4.7)
        self.assertEqual(data["ratings"], 3)

    def test_a_book_without_ratings_has_null_rating_and_zero_count(self):
        book = add_book()
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data[0]["id"], book["id"])
        self.assertIsNone(data[0]["rating"])
        self.assertEqual(data[0]["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_are_400(self):
        book = add_book()
        message = {"error": "stars must be a number from 1 to 5"}
        for stars in (0, 6, -1, 2.5, "3", True, None):
            with self.subTest(stars=stars):
                self.assertEqual(rate(book["id"], stars), (400, message))

    def test_max_stars_setting_is_read_when_used(self):
        book = add_book()
        old = config.MAX_STARS
        config.MAX_STARS = 10
        try:
            self.assertEqual(rate(book["id"], 8)[0], 200)
            self.assertEqual(
                rate(book["id"], 11),
                (400, {"error": "stars must be a number from 1 to 10"}),
            )
        finally:
            config.MAX_STARS = old


class TestMinRating(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.low = add_book("Low", "A")
        self.high = add_book("High", "B")
        add_book("Unrated", "C")
        rate(self.low["id"], 2)
        rate(self.high["id"], 5)

    def titles(self, target):
        status, data = server.dispatch("GET", target)
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_min_rating_keeps_books_at_or_above_it(self):
        self.assertEqual(self.titles("/books?min_rating=2"), ["Low", "High"])
        self.assertEqual(self.titles("/books?min_rating=3"), ["High"])

    def test_unrated_books_are_left_out_by_min_rating(self):
        self.assertNotIn("Unrated", self.titles("/books?min_rating=1"))

    def test_paging_counts_only_the_filtered_books(self):
        old = config.PAGE_SIZE
        config.PAGE_SIZE = 1
        try:
            self.assertEqual(self.titles("/books?min_rating=1"), ["Low"])
            self.assertEqual(self.titles("/books?min_rating=1&page=2"), ["High"])
            self.assertEqual(self.titles("/books?min_rating=1&page=3"), [])
        finally:
            config.PAGE_SIZE = old

    def test_bad_min_rating_is_400(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "x", "2.5"):
            with self.subTest(value=value):
                self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message))


class TestTopRoute(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.books = [add_book(str(i), "A") for i in range(5)]

    def top_titles(self):
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        return [b["title"] for b in data]

    def test_no_ratings_gives_an_empty_list(self):
        self.assertEqual(self.top_titles(), [])

    def test_top_is_sorted_by_rating_then_id_and_limited_to_top_count(self):
        rate(self.books[0]["id"], 3)  # 3.0
        rate(self.books[1]["id"], 5)  # 5.0
        rate(self.books[2]["id"], 5)  # 5.0
        rate(self.books[3]["id"], 4)  # 4.0
        rate(self.books[4]["id"], 1)  # 1.0
        self.assertEqual(config.TOP_COUNT, 3)
        self.assertEqual(self.top_titles(), ["1", "2", "3"])

    def test_top_leaves_out_books_without_a_rating(self):
        rate(self.books[4]["id"], 2)
        self.assertEqual(self.top_titles(), ["4"])


class TestRateCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating_with_one_decimal(self):
        add_book()
        self.assertEqual(run_cli("rate", "1", "4"), (0, ["book 1 rated 4.0"]))
        self.assertEqual(run_cli("rate", "1", "5"), (0, ["book 1 rated 4.5"]))

    def test_rate_prints_the_route_message_and_returns_1(self):
        add_book()
        self.assertEqual(
            run_cli("rate", "1", "9"),
            (1, ["stars must be a number from 1 to 5"]),
        )
        self.assertEqual(run_cli("rate", "7", "3"), (1, ["no such book"]))

    def test_rate_without_two_arguments_is_an_error(self):
        code, _ = run_cli("rate", "1")
        self.assertEqual(code, 1)


class TestTopCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_top_without_ratings_says_so(self):
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_top_prints_book_lines_with_the_rating_mark(self):
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(1, 4)
        rate(1, 5)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["1  Dune, by Herbert *4.5"])


class TestBookLines(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_listing_marks_only_rated_books(self):
        add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(1, 4)
        rate(1, 5)
        _, lines = run_cli("books")
        self.assertEqual(lines, ["1  Dune, by Herbert *4.5", "2  Emma, by Austen"])


if __name__ == "__main__":
    unittest.main()
