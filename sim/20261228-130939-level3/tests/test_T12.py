import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch("POST", "/books", {"title": title, "author": "Herbert"})[1]

    def test_reference_status_and_filtered_books(self):
        book = self.add_book()
        self.assertFalse(book["reference"])
        status, changed = server.dispatch("POST", "/books/reference", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertTrue(changed["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=yes")[1][0]["id"], book["id"])
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])
        self.assertEqual(server.dispatch("POST", "/books/reference",
                                         {"id": book["id"], "reference": False})[1]["reference"], False)

    def test_reference_books_cannot_be_lent(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        answer = server.dispatch("POST", "/loans",
                                 {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(answer, (409, {"error": "the book stays in the library"}))
        self.assertEqual(models.LOANS, [])

    def test_reference_limit_is_configurable(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        try:
            config.MAX_REFERENCE_BOOKS = 1
            first = self.add_book("one")
            second = self.add_book("two")
            self.assertEqual(server.dispatch("POST", "/books/reference", {"id": first["id"]})[0], 200)
            self.assertEqual(server.dispatch("POST", "/books/reference", {"id": second["id"]}),
                             (409, {"error": "too many reference books"}))
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_reference_commands(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["references"], out), 0)
        self.assertIn("(reference)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["unreference", str(book["id"])], out), 0)
        self.assertIn("book 1 can be lent", out.getvalue())
