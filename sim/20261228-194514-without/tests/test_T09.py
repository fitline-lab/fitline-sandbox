import io
import unittest
from unittest import mock

from shelf import cli, config, models, server


def run_cli(*argv):
    out = io.StringIO()
    code = cli.main(list(argv), out)
    return code, out.getvalue().splitlines()


def add_book(title, author="A"):
    _, book = server.dispatch("POST", "/books", {"title": title, "author": author})
    return book["id"]


def rate(book_id, stars):
    return server.dispatch("POST", "/books/rate", {"id": book_id, "stars": stars})


class TestRatings(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_a_new_book_has_no_rating(self):
        status, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        self.assertEqual(status, 201)
        self.assertIsNone(book["rating"])
        self.assertEqual(book["ratings"], 0)

    def test_rate_answers_the_book_with_the_average(self):
        dune = add_book("Dune")
        status, book = rate(dune, 4)
        self.assertEqual(status, 200)
        self.assertEqual(book["id"], dune)
        self.assertEqual(book["rating"], 4.0)
        self.assertEqual(book["ratings"], 1)
        _, book = rate(dune, 5)
        self.assertEqual(book["rating"], 4.5)
        self.assertEqual(book["ratings"], 2)

    def test_the_average_is_rounded_to_one_decimal(self):
        dune = add_book("Dune")
        for stars in (5, 5, 4):
            _, book = rate(dune, stars)
        self.assertEqual(book["rating"], 4.7)

    def test_unknown_book_is_404(self):
        self.assertEqual(rate(99, 3), (404, {"error": "no such book"}))

    def test_stars_out_of_range_or_not_whole_are_400(self):
        dune = add_book("Dune")
        message = {"error": "stars must be a number from 1 to %d" % config.MAX_STARS}
        for stars in (0, 6, 2.5, "3", None, True):
            self.assertEqual(rate(dune, stars), (400, message), stars)

    def test_the_max_stars_setting_is_read_when_used(self):
        dune = add_book("Dune")
        with mock.patch.object(config, "MAX_STARS", 10):
            self.assertEqual(rate(dune, 8)[0], 200)
        self.assertEqual(rate(dune, 8), (400, {"error": "stars must be a number from 1 to 5"}))

    def test_min_rating_filters_and_paging_counts_only_those(self):
        dune = add_book("Dune")
        emma = add_book("Emma")
        add_book("Unrated")
        rate(dune, 5)
        rate(emma, 3)
        _, books = server.dispatch("GET", "/books?min_rating=4")
        self.assertEqual([b["id"] for b in books], [dune])
        _, books = server.dispatch("GET", "/books?min_rating=3&page=2")
        self.assertEqual(books, [])

    def test_min_rating_must_be_a_whole_number_from_1_to_max(self):
        message = {"error": "min_rating must be a number from 1 to 5"}
        for value in ("0", "6", "abc", "2.5"):
            self.assertEqual(server.dispatch("GET", "/books?min_rating=" + value), (400, message), value)

    def test_top_gives_the_best_rated_by_rating_then_id(self):
        a = add_book("A")
        b = add_book("B")
        c = add_book("C")
        d = add_book("D")
        add_book("Unrated")
        rate(a, 4)
        rate(b, 5)
        rate(c, 5)
        rate(d, 2)
        status, books = server.dispatch("GET", "/books/top")
        self.assertEqual(status, 200)
        self.assertEqual([x["id"] for x in books], [b, c, a])

    def test_top_count_setting_is_read_when_used(self):
        ids = [add_book("T%d" % i) for i in range(4)]
        for i, book_id in enumerate(ids):
            rate(book_id, i + 1)
        with mock.patch.object(config, "TOP_COUNT", 1):
            _, books = server.dispatch("GET", "/books/top")
        self.assertEqual([x["id"] for x in books], [ids[3]])

    def test_rate_command_prints_the_rating(self):
        dune = add_book("Dune")
        self.assertEqual(run_cli("rate", str(dune), "4"), (0, ["book %d rated 4.0" % dune]))
        code, lines = run_cli("rate", str(dune), "5")
        self.assertEqual((code, lines), (0, ["book %d rated 4.5" % dune]))

    def test_rate_command_refuses_with_the_message(self):
        dune = add_book("Dune")
        self.assertEqual(run_cli("rate", "99", "3"), (1, ["no such book"]))
        self.assertEqual(
            run_cli("rate", str(dune), "9"),
            (1, ["stars must be a number from 1 to 5"]),
        )

    def test_top_command_lists_rated_books_with_the_mark(self):
        dune = add_book("Dune", "Herbert")
        add_book("Emma", "Austen")
        rate(dune, 4)
        rate(dune, 5)
        code, lines = run_cli("top")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["%d  Dune, by Herbert *4.5" % dune])

    def test_top_command_without_rated_books(self):
        add_book("Emma")
        self.assertEqual(run_cli("top"), (0, ["no rated books"]))

    def test_books_command_marks_only_rated_books(self):
        dune = add_book("Dune", "Herbert")
        emma = add_book("Emma", "Austen")
        rate(dune, 4)
        rate(dune, 5)
        _, lines = run_cli("books")
        self.assertTrue(lines[0].endswith(" *4.5"))
        self.assertTrue(lines[0].startswith("%d  Dune, by Herbert" % dune))
        self.assertTrue(lines[1].startswith("%d  Emma, by Austen" % emma))
        self.assertFalse(lines[1].endswith(" *4.5"))


if __name__ == "__main__":
    unittest.main()
