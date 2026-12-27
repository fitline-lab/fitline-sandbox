import io
import unittest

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

    def test_rate_answers_the_book(self):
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
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.5)
        self.assertEqual(data[0]["ratings"], 2)
        rate(book["id"], 5)
        _, data = server.dispatch("GET", "/books")
        self.assertEqual(data[0]["rating"], 4.7)
        self.assertEqual(data[0]["ratings"], 3)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_must_be_in_range(self):
        book = add_book("Dune")
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, 6, 2.5, "3", None, True):
            self.assertEqual(rate(book["id"], stars), (400, message), stars)

    def test_min_rating_filters_the_books(self):
        low = add_book("Low")
        high = add_book("High")
        add_book("Unrated")
        rate(low["id"], 2)
        rate(high["id"], 5)
        status, data = server.dispatch("GET", "/books?min_rating=3")
        self.assertEqual(status, 200)
        self.assertEqual([b["title"] for b in data], ["High"])

    def test_min_rating_counts_for_paging(self):
        for i in range(config.PAGE_SIZE + 1):
            book = add_book("Book %d" % i)
            rate(book["id"], 1 if i % 2 else 5)
        _, data = server.dispatch("GET", "/books?min_rating=5&page=2")
        self.assertEqual(data, [])
        _, data = server.dispatch("GET", "/books?min_rating=5")
        self.assertEqual(len(data), (config.PAGE_SIZE + 2) // 2)

    def test_min_rating_must_be_in_range(self):
        message = {"error": "min_rating must be a number from 1 to %d" % config.MAX_STARS}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value),
                             (400, message), value)

    def test_top_is_the_best_rated_by_rating_then_id(self):
        a = add_book("A")
        b = add_book("B")
        c = add_book("C")
        add_book("D unrated")
        rate(a["id"], 4)
        rate(b["id"], 5)
        rate(c["id"], 4)
        status, data = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["title"] for x in data], ["B", "A", "C"])

    def test_top_has_at_most_top_count(self):
        for i in range(config.TOP_COUNT + 2):
            rate(add_book("Book %d" % i)["id"], 3)
        _, data = server.dispatch("GET", "/books/top")
        self.assertEqual(len(data), config.TOP_COUNT)

    def test_top_is_empty_without_ratings(self):
        add_book("Dune")
        self.assertEqual(server.dispatch("GET", "/books/top"), (200, []))


class TestRatingsCommands(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_rate_prints_the_rating(self):
        book = add_book("Dune")
        rate(book["id"], 4)
        rate(book["id"], 5)
        # Ratings so far: 4, 5. Adding 5 gives 14/3, rounded to 4.7.
        self.assertEqual(run_cli("rate", str(book["id"]), "5"),
                         (0, ["book %d rated 4.7" % book["id"]]))
        # Then 4, 5, 5, 4 gives 4.5.
        code, lines = run_cli("rate", str(book["id"]), "4")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["book %d rated 4.5" % book["id"]])

    def test_rate_failure_prints_the_message_and_returns_1(self):
        code, lines = run_cli("rate", "99", "3")
        self.assertEqual((code, lines), (1, ["no such book"]))
        code, lines = run_cli("rate", "1", "9")
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["stars must be a number from 1 to %d" % config.MAX_STARS])

    def test_books_line_ends_with_the_rating(self):
        dune = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(dune["id"], 4)
        rate(dune["id"], 5)
        _, lines = run_cli("books")
        self.assertEqual(lines[0], "%d  Dune, by Herbert *4.5" % dune["id"])
        self.assertEqual(lines[1], "2  Emma, by Austen")

    def test_top_lists_the_best_books(self):
        dune = add_book("Dune", "Herbert")
        emma = add_book("Emma", "Austen")
        rate(emma["id"], 3)
        rate(dune["id"], 5)
        _, lines = run_cli("top")
        self.assertEqual(lines, [
            "%d  Dune, by Herbert *5.0" % dune["id"],
            "%d  Emma, by Austen *3.0" % emma["id"],
        ])

    def test_top_without_ratings(self):
        add_book("Dune")
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))


if __name__ == "__main__":
    unittest.main()
