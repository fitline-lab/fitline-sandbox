import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_reference_books_cannot_be_lent_and_can_be_filtered(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        self.assertEqual(server.dispatch("POST", "/books/reference", {"id": book["id"]}),
                         (200, dict(book, reference=True)))
        self.assertEqual(server.dispatch("GET", "/books?reference=yes")[1][0]["reference"], True)
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.assertEqual(server.dispatch("POST", "/loans",
                                         {"book_id": book["id"], "member_id": member["id"]}),
                         (409, {"error": "the book stays in the library"}))

    def test_reference_limit_and_cli(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = server.dispatch("POST", "/books", {"title": "A", "author": "a"})[1]
            second = server.dispatch("POST", "/books", {"title": "B", "author": "b"})[1]
            self.assertEqual(server.dispatch("POST", "/books/reference", {"id": first["id"]})[0], 200)
            self.assertEqual(server.dispatch("POST", "/books/reference", {"id": second["id"]}),
                             (409, {"error": "too many reference books"}))
            out = io.StringIO()
            self.assertEqual(cli.main(["references"], out), 0)
            self.assertIn("A, by a (reference)", out.getvalue())
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit
