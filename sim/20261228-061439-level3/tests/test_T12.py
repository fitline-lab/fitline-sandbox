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

    def test_reference_book_is_marked_and_cannot_be_lent(self):
        book = self.add_book()
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": book["id"]})[1]["reference"],
            True,
        )
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"],
            book["id"],
        )
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        self.assertEqual(
            server.dispatch("POST", "/loans", {
                "book_id": book["id"], "member_id": member["id"],
            }),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_validation_and_limit(self):
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {}),
            (400, {"error": "id is needed"}),
        )
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": 99}),
            (404, {"error": "no such book"}),
        )
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = self.add_book()
            second = self.add_book("Foundation")
            self.assertEqual(server.dispatch(
                "POST", "/books/reference", {"id": first["id"]})[0], 200)
            self.assertEqual(
                server.dispatch("POST", "/books/reference", {"id": second["id"]}),
                (409, {"error": "too many reference books"}),
            )
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_cli_reference_commands_and_listing(self):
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
