import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def add_book(title, author="Someone"):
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
        book = add_book("Dune")
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_rate_answers_the_book_with_its_rating(self):
        book = add_book("Dune")
        status, data = rate(book["id"], 4)
        self.assertEqual(status, 200)
        self.assertEqual(data["id"], book["id"])
        self.assertEqual(data["rating"], 4.0)
        self.assertEqual(data["ratings"], 1)

    def test_rating_is_the_average_rounded_to_one_decimal(self):
        book = add_book("Dune")
        rate(book["id"], 4)
        rate(book["id"], 5)
        rate(book["id"], 5)
        _, data = rate(book["id"], 4)
        self.assertEqual(data["rating"], 4.5)
        self.assertEqual(data["ratings"], 4)
        _, data = rate(book["id"], 1)
        self.assertEqual(data["rating"], 3.8)  # 19 / 5

    def test_rate_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_rate_bad_stars_is_400(self):
        book = add_book("Dune")
        message = "stars must be a number from 1 to %d" % config.MAX_STARS
        for stars in (0, 6, 2.5, "3", None, True):
            self.assertEqual(rate(book["id"], stars), (400, {"error": message}))

    def test_the_stars_limit_is_read_when_used(self):
        book = add_book("Dune")
        with mock.patch.object(config, "MAX_STARS", 3):
            self.assertEqual(rate(book["id"], 4)[0], 400)
            self.assertEqual(rate(book["id"], 3)[0], 200)

    def test_min_rating_filters_the_books(self):
        dune = add_book("Dune")
        add_book("Emma")
        rate(dune["id"], 4)
        _, books = server.dispatch("GET", "/books?min_rating=4")
        self.assertEqual([b["id"] for b in books], [dune["id"]])
        _, books = server.dispatch("GET", "/books?min_rating=5")
        self.assertEqual(books, [])

    def test_min_rating_counts_only_the_filtered_books_in_paging(self):
        # 20 unrated books come first; 3 rated books follow.
        for i in range(config.PAGE_SIZE):
            add_book("Plain %d" % i)
        rated = [add_book("Book %d" % i) for i in range(3)]
        for book in rated:
            rate(book["id"], 5)
        # Unfiltered, page 2 has the 3 rated books; filtered, they all fit on page 1.
        _, page = server.dispatch("GET", "/books?page=2")
        self.assertEqual(len(page), 3)
        _, page = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual(page, [])
        _, page = server.dispatch("GET", "/books?min_rating=5")
        self.assertEqual([b["id"] for b in page], [b["id"] for b in rated])

    def test_min_rating_out_of_range_is_400(self):
        message = "min_rating must be a number from 1 to %d" % config.MAX_STARS
        for value in ("0", "6", "x", "2.5"):
            status, data = server.dispatch("GET", "/books?min_rating=" + value)
            self.assertEqual(status, 400)
            self.assertEqual(data, {"error": message})

    def test_top_is_the_best_rated_books_by_rating_then_id(self):
        books = [add_book("Book %d" % i) for i in range(5)]
        rate(books[0]["id"], 3)
        rate(books[1]["id"], 5)
        rate(books[2]["id"], 5)
        rate(books[3]["id"], 4)
        status, top = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in top],
                         [books[1]["id"], books[2]["id"], books[3]["id"]])

    def test_top_leaves_out_books_without_a_rating(self):
        book = add_book("Dune")
        _, top = server.dispatch("GET", "/books/top")
        self.assertEqual(top, [])
        rate(book["id"], 2)
        _, top = server.dispatch("GET", "/books/top")
        self.assertEqual([b["id"] for b in top], [book["id"]])


class TestRatingsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_command_prints_the_rating(self):
        book = add_book("Dune")
        run_cli("rate", str(book["id"]), "4")
        code, lines = run_cli("rate", str(book["id"]), "5")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.5" % book["id"]])

    def test_rate_command_prints_the_error_and_returns_1(self):
        book = add_book("Dune")
        code, lines = run_cli("rate", str(book["id"]), "9")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["stars must be a number from 1 to %d" % config.MAX_STARS])
        code, lines = run_cli("rate", "99", "3")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["no such book"])

    def test_top_command_without_ratings(self):
        add_book("Dune")
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["no rated books"])

    def test_top_command_lists_the_top_books(self):
        dune = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(dune["id"], 4)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Dune, by Herbert *4.0" % dune["id"]])

    def test_books_command_marks_rated_books_only(self):
        dune = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(dune["id"], 4)
        rate(dune["id"], 5)
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.5" % dune["id"])
        self.assertNotIn(" *", lines[1])

    def test_rate_and_top_are_in_the_command_table(self):
        self.assertIn("rate", cli.COMMANDS)
        self.assertIn("top", cli.COMMANDS)
        for name in ("rate", "top"):
            self.assertTrue(cli.COMMANDS[name][1])


if __name__ == "__main__":
    unittest.main()
