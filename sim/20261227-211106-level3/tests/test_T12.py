import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def book(self, title="Dune"):
        return server.dispatch("POST", "/books", {
            "title": title, "author": "Herbert",
        })[1]

    def test_reference_route_and_filter(self):
        book = self.book()
        status, answer = server.dispatch("POST", "/books/reference",
                                         {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=yes")[1],
                         [answer])
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])

    def test_reference_books_cannot_be_lent(self):
        book = self.book()
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        server.dispatch("POST", "/members", {"name": "Ada"})
        status, answer = server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": 1,
        })
        self.assertEqual((status, answer["error"]),
                         (409, "the book stays in the library"))

    def test_reference_limit_is_read_from_config(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first, second = self.book(), self.book("Foundation")
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                              {"id": first["id"]})[0], 200)
            status, answer = server.dispatch("POST", "/books/reference",
                                             {"id": second["id"]})
            self.assertEqual((status, answer["error"]),
                             (409, "too many reference books"))
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_commands_mark_and_list_reference_books(self):
        book = self.book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        cli.main(["references"], out)
        self.assertIn("(reference)", out.getvalue())
