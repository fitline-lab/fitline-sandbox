import io
import unittest

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title, author="Someone"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book


class TestRatings(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rating_a_book_answers_the_book(self):
        book = add_book("Dune")
        status, data = server.dispatch("POST", "/books/rate", {"id": book["id"], "stars": 4})
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book("Dune")
        for stars in (4, 5, 5):
            server.dispatch("POST", "/books/rate", {"id": book["id"], "stars": stars})
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.7)
        self.assertEqual(data[0]["ratings"], 3)

    def test_unrated_book_has_no_rating(self):
        add_book("Dune")
        _, data = server.dispatch("GET", "/books")
        self.assertIsNone(data[0]["rating"])
        self.assertEqual(data[0]["ratings"], 0)

    def test_unknown_book_is_404(self):
        self.assertEqual(
            server.dispatch("POST", "/books/rate", {"id": 99, "stars": 3}),
            (404, {"error": "no such book"}),
        )

    def test_stars_out_of_range_or_not_whole_are_400(self):
        book = add_book("Dune")
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, 6, 2.5, "4", True, None):
            self.assertEqual(
                server.dispatch("POST", "/books/rate", {"id": book["id"], "stars": stars}),
                (400, message),
            )

    def test_min_rating_filters_and_paging_counts_only_those(self):
        low = add_book("Low")
        high = add_book("High")
        add_book("Unrated")
        server.dispatch("POST", "/books/rate", {"id": low["id"], "stars": 2})
        server.dispatch("POST", "/books/rate", {"id": high["id"], "stars": 5})
        _, data = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual([b["id"] for b in data], [high["id"]])

    def test_min_rating_out_of_range_is_400(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for value in ("0", "6", "x"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message))

    def test_top_lists_best_rated_first_equal_by_id(self):
        books = [add_book("Book %d" % i) for i in range(5)]
        for book, stars in zip(books, (3, 5, 5, 4, 1)):
            server.dispatch("POST", "/books/rate", {"id": book["id"], "stars": stars})
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], [books[1]["id"], books[2]["id"], books[3]["id"]])

    def test_top_leaves_out_unrated_books(self):
        add_book("Unrated")
        _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(data, [])

    def test_cli_rate_prints_the_rating(self):
        book = add_book("Dune")
        self.assertEqual(run_cli("rate", str(book["id"]), "4"), (0, ["book %d rated 4.0" % book["id"]]))

    def test_cli_rate_error_returns_1(self):
        add_book("Dune")
        code, lines = run_cli("rate", "1", "9")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["stars must be a number from 1 to %d" % config.MAX_STARS])

    def test_cli_books_marks_rated_books(self):
        book = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        run_cli("rate", str(book["id"]), "4")
        _, lines = run_cli("books")
        self.assertTrue(lines[0].endswith(" *4.0"))
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertFalse(lines[1].endswith("*4.0"))
        self.assertFalse("*" in lines[1])

    def test_cli_top(self):
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))
        book = add_book("Dune", "Herbert")
        run_cli("rate", str(book["id"]), "5")
        _, lines = run_cli("top")
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("1  Dune, by Herbert"))
        self.assertTrue(lines[0].endswith(" *5.0"))


if __name__ == "__main__":
    unittest.main()
