import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch("POST", "/books", {
            "title": title, "author": "Herbert",
        })[1]

    def test_reference_status_and_filter(self):
        book = self.add_book()
        self.assertFalse(book["reference"])
        self.assertEqual(server.dispatch("POST", "/books/reference", {
            "id": book["id"],
        })[1]["reference"], True)
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"],
            book["id"],
        )
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])

    def test_reference_validation_and_limit(self):
        self.assertEqual(server.dispatch("POST", "/books/reference", {})[1],
                         {"error": "id is needed"})
        self.assertEqual(server.dispatch("POST", "/books/reference",
                                         {"id": 99})[1],
                         {"error": "no such book"})
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = self.add_book("First")
            second = self.add_book("Second")
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                              {"id": first["id"]})[0], 200)
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                              {"id": second["id"]})[1],
                             {"error": "too many reference books"})
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_reference_books_cannot_be_lent_and_can_be_unreferenced(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        status, answer = server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": member["id"],
        })
        self.assertEqual((status, answer),
                         (409, {"error": "the book stays in the library"}))
        self.assertEqual(server.dispatch("POST", "/books/reference", {
            "id": book["id"], "reference": False,
        })[0], 200)
        self.assertEqual(server.dispatch("POST", "/loans", {
            "book_id": book["id"], "member_id": member["id"],
        })[0], 201)

    def test_cli_reference_commands_and_listing(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        cli.main(["references"], out)
        self.assertIn("Dune, by Herbert (reference)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["unreference", str(book["id"])], out), 0)
        self.assertEqual(cli.main(["references"], out), 0)
        self.assertIn("no reference books", out.getvalue())
