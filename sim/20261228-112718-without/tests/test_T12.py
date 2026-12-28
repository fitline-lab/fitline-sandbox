import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch(
            "POST", "/books", {"title": title, "author": "Herbert"}
        )[1]

    def test_reference_book_is_marked_and_cannot_be_lent(self):
        book = self.add_book()
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertTrue(
            server.dispatch(
                "POST", "/books/reference", {"id": book["id"]}
            )[1]["reference"]
        )
        self.assertEqual(
            server.dispatch(
                "POST",
                "/loans",
                {"book_id": book["id"], "member_id": member["id"]},
            ),
            (409, {"error": "the book stays in the library"}),
        )

    def test_reference_filter_pages_filtered_books(self):
        first = self.add_book()
        second = self.add_book("Foundation")
        server.dispatch("POST", "/books/reference", {"id": first["id"]})
        old_size = config.PAGE_SIZE
        config.PAGE_SIZE = 1
        try:
            self.assertEqual(
                server.dispatch("GET", "/books?reference=yes&page=1")[1][0]["id"],
                first["id"],
            )
            self.assertEqual(
                server.dispatch("GET", "/books?reference=no&page=1")[1][0]["id"],
                second["id"],
            )
        finally:
            config.PAGE_SIZE = old_size

    def test_reference_command_marks_book_and_lists_it(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("stays in the library", out.getvalue())
        out = io.StringIO()
        cli.main(["references"], out)
        self.assertIn("(reference)", out.getvalue())
