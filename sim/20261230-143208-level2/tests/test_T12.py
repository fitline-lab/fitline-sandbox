import io
import unittest

from shelf import cli, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def book(self):
        return server.dispatch(
            "POST", "/books", {"title": "Dune", "author": "Herbert"}
        )[1]

    def test_reference_book_is_marked_and_cannot_be_lent(self):
        book = self.book()
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        server.dispatch("POST", "/members", {"name": "Ada"})
        status, answer = server.dispatch(
            "POST", "/loans", {"book_id": book["id"], "member_id": 1}
        )
        self.assertEqual((status, answer["error"]), (409, "the book stays in the library"))

    def test_reference_filter_and_cli(self):
        book = self.book()
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"], book["id"]
        )
        output = io.StringIO()
        self.assertEqual(cli.main(["references"], output), 0)
        self.assertIn("(reference)", output.getvalue())
