import io
import unittest

from shelf import cli, config, models, server


class TestReferenceBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_book(self, title="Dune"):
        return server.dispatch("POST", "/books",
                               {"title": title, "author": "Herbert"})[1]

    def test_new_books_are_not_reference_books(self):
        book = self.add_book()
        self.assertFalse(book["reference"])

    def test_make_list_and_unreference_book(self):
        book = self.add_book()
        status, answer = server.dispatch("POST", "/books/reference",
                                         {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertTrue(answer["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=yes")[1],
                         [answer])
        status, answer = server.dispatch("POST", "/books/reference",
                                         {"id": book["id"], "reference": False})
        self.assertEqual(status, 200)
        self.assertFalse(answer["reference"])
        self.assertEqual(server.dispatch("GET", "/books?reference=no")[1],
                         [answer])

    def test_reference_route_errors(self):
        self.assertEqual(server.dispatch("POST", "/books/reference", {}),
                         (400, {"error": "id is needed"}))
        self.assertEqual(server.dispatch("POST", "/books/reference", {"id": 1}),
                         (404, {"error": "no such book"}))
        book = self.add_book()
        models.add_member("Ada")
        server.dispatch("POST", "/loans",
                        {"book_id": book["id"], "member_id": 1})
        self.assertEqual(server.dispatch("POST", "/books/reference",
                                         {"id": book["id"]}),
                         (409, {"error": "the book is out"}))

    def test_reference_book_cannot_be_lent(self):
        book = self.add_book()
        models.add_member("Ada")
        server.dispatch("POST", "/books/reference", {"id": book["id"]})
        self.assertEqual(server.dispatch("POST", "/loans",
                                         {"book_id": book["id"], "member_id": 1}),
                         (409, {"error": "the book stays in the library"}))
        self.assertEqual(models.LOANS, [])

    def test_reference_limit_is_configurable(self):
        old_limit = config.MAX_REFERENCE_BOOKS
        try:
            config.MAX_REFERENCE_BOOKS = 1
            first = self.add_book("One")
            second = self.add_book("Two")
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                              {"id": first["id"]})[0], 200)
            self.assertEqual(server.dispatch("POST", "/books/reference",
                                              {"id": second["id"]}),
                             (409, {"error": "too many reference books"}))
        finally:
            config.MAX_REFERENCE_BOOKS = old_limit

    def test_reference_query_and_paging(self):
        first = self.add_book("One")
        second = self.add_book("Two")
        third = self.add_book("Three")
        server.dispatch("POST", "/books/reference", {"id": first["id"]})
        server.dispatch("POST", "/books/reference", {"id": third["id"]})
        self.assertEqual(server.dispatch("GET", "/books?reference=maybe")[0], 400)
        old_size = config.PAGE_SIZE
        try:
            config.PAGE_SIZE = 1
            self.assertEqual(len(server.dispatch("GET", "/books?reference=yes&page=2")[1]), 1)
            self.assertEqual(server.dispatch("GET", "/books?reference=no")[1][0]["id"],
                             second["id"])
        finally:
            config.PAGE_SIZE = old_size

    def test_commands_mark_and_change_reference_books(self):
        book = self.add_book()
        out = io.StringIO()
        self.assertEqual(cli.main(["reference", str(book["id"])], out), 0)
        out = io.StringIO()
        cli.main(["books"], out)
        self.assertIn("(reference)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["unreference", str(book["id"])], out), 0)
        self.assertEqual(cli.main(["references"], io.StringIO()), 0)
