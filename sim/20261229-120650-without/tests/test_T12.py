import io
import unittest

from shelf import cli, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch(
            "POST", "/books", {"title": title, "author": "Herbert"}
        )[1]

    def test_reference_route_and_filtered_books(self):
        book = self.add_book()
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": book["id"]})[1][
                "reference"
            ],
            True,
        )
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"], book["id"]
        )
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1], [])

    def test_reference_books_cannot_be_lent_and_can_be_unreferenced(self):
        book = self.add_book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        status, data = server.dispatch(
            "POST",
            "/loans",
            {"book_id": book["id"], "member_id": member["id"]},
        )
        self.assertEqual((status, data["error"]), (409, "the book stays in the library"))
        server.dispatch(
            "POST", "/books/reference", {"id": book["id"], "reference": False}
        )
        self.assertEqual(
            server.dispatch(
                "POST",
                "/loans",
                {"book_id": book["id"], "member_id": member["id"]},
            )[0],
            201,
        )

    def test_reference_commands(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book 1 stays in the library", out.getvalue())
        out = io.StringIO()
        cli.main(["references"], out)
        self.assertIn("(reference)", out.getvalue())
