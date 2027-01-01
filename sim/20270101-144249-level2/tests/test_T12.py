import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def book(self, title="Dune"):
        return server.dispatch(
            "POST", "/books", {"title": title, "author": "Herbert"}
        )[1]

    def test_books_have_reference_flag_and_can_be_marked(self):
        book = self.book()
        self.assertFalse(book["reference"])
        status, marked = server.dispatch(
            "POST", "/books/reference", {"id": book["id"]}
        )
        self.assertEqual(status, 200)
        self.assertTrue(marked["reference"])
        self.assertEqual(
            server.dispatch("GET", "/books?reference=yes")[1][0]["id"],
            book["id"],
        )

    def test_reference_validation_and_loan_protection(self):
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {})[1],
            {"error": "id is needed"},
        )
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": 99})[1],
            {"error": "no such book"},
        )
        book = self.book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch(
            "POST", "/loans",
            {"book_id": book["id"], "member_id": member["id"]},
        )
        self.assertEqual(
            server.dispatch("POST", "/books/reference", {"id": book["id"]})[1],
            {"error": "the book is out"},
        )

    def test_reference_books_cannot_be_lent_and_can_be_unreferenced(self):
        book = self.book()
        member = server.dispatch("POST", "/members", {"name": "Ada"})[1]
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        status, data = server.dispatch(
            "POST", "/loans",
            {"book_id": book["id"], "member_id": member["id"]},
        )
        self.assertEqual((status, data), (409, {"error": "the book stays in the library"}))
        status, book = server.dispatch(
            "POST", "/books/reference", {"id": book["id"], "reference": False}
        )
        self.assertEqual(status, 200)
        self.assertFalse(book["reference"])

    def test_reference_limit_and_filtered_paging(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        old_page = config.PAGE_SIZE
        try:
            config.MAX_REFERENCE_BOOKS = 2
            config.PAGE_SIZE = 1
            books = [self.book(str(i)) for i in range(3)]
            for book in books[:2]:
                self.assertEqual(
                    server.dispatch("POST", "/books/reference", {"id": book["id"]})[0],
                    200,
                )
            self.assertEqual(
                server.dispatch("POST", "/books/reference", {"id": books[2]["id"]})[1],
                {"error": "too many reference books"},
            )
            self.assertEqual(
                len(server.dispatch("GET", "/books?reference=yes&page=2")[1]), 1
            )
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit
            config.PAGE_SIZE = old_page

    def test_cli_reference_commands_and_listing(self):
        book = self.book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        self.assertIn("book %d stays in the library" % book["id"], out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["books"], out), 0)
        self.assertIn("(reference)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["unreference", str(book["id"])], out), 0)
        self.assertIn("book %d can be lent" % book["id"], out.getvalue())
