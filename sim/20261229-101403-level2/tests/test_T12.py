import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()
        self.old_limit = config.MAX_REFERENCE_BOOKS

    def tearDown(self):
        config.MAX_REFERENCE_BOOKS = self.old_limit

    def add_book(self, title="Dune"):
        return server.dispatch(
            "POST", "/books", {"title": title, "author": "Herbert"}
        )[1]

    def test_reference_book_is_marked_and_cannot_be_lent(self):
        book = self.add_book()
        status, answer = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(
            server.dispatch(
                "POST", "/loans", {"book_id": book["id"], "member_id": 1}
            ),
            (404, {"error": "no such member"}),
        )
        server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual(
            server.dispatch(
                "POST", "/loans", {"book_id": book["id"], "member_id": 1}
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_filter_pages_and_limit(self):
        first = self.add_book()
        second = self.add_book("Foundation")
        server.dispatch("POST", "/books/reference", {"id": first["id"]})
        status, books = server.dispatch("GET", "/books?reference=yes")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in books], [first["id"]])
        self.assertFalse(
            server.dispatch("GET", "/books?reference=no")[1][0]["reference"]
        )
        self.assertEqual(
            server.dispatch("GET", "/books?reference=maybe"),
            (400, {"error": "reference must be yes or no"}),
        )
        config.MAX_REFERENCE_BOOKS = 1
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": second["id"]}),
            (409, {"error": "too many reference books"}),
        )

    def test_cli_reference_commands_and_book_marks(self):
        book = self.add_book()
        output = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], output), 0)
        self.assertIn("book 1 stays in the library", output.getvalue())
        output = io.StringIO()
        self.assertEqual(cli.main(["books"], output), 0)
        self.assertIn("(reference)", output.getvalue())
        output = io.StringIO()
        self.assertEqual(cli.main(["unreference", "1"], output), 0)
        self.assertIn("book 1 can be lent", output.getvalue())
        output = io.StringIO()
        self.assertEqual(cli.main(["references"], output), 0)
        self.assertEqual(output.getvalue(), "no reference books\n")
