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

    def test_reference_book_routes_and_filtering(self):
        book = self.add_book()
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(
            server.dispatch("POST", "/loans", {
                "book_id": book["id"], "member_id": 1,
            }),
            (404, {"error": "no such member"}),
        )
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"],
            book["id"],
        )
        self.assertEqual(server.dispatch(
            "POST", "/books/reference", {"id": book["id"], "reference": False}
        )[1]["reference"], False)

    def test_reference_limit_is_dynamic(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        config.MAX_REFERENCE_BOOKS = 1
        try:
            first = self.add_book("One")
            second = self.add_book("Two")
            self.assertEqual(server.dispatch(
                "POST", "/books/reference", {"id": first["id"]})[0], 200)
            self.assertEqual(server.dispatch(
                "POST", "/books/reference", {"id": second["id"]}),
                (409, {"error": "too many reference books"}))
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_commands_mark_reference_books(self):
        book = self.add_book()
        output = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], output), 0)
        output = io.StringIO()
        cli.main(["books"], output)
        self.assertIn("(reference)", output.getvalue())
        output = io.StringIO()
        cli.main(["references"], output)
        self.assertIn("Dune, by Herbert", output.getvalue())
