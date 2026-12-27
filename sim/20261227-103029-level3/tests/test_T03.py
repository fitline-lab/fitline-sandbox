import unittest

from shelf import config, models, routes, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_get_books_empty_is_200_and_empty_list(self):
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_get_books_lists_id_title_author(self):
        models.add_book("Dune", "Frank Herbert")
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [{"id": 1, "title": "Dune", "author": "Frank Herbert"}])

    def test_get_books_is_paged_by_page_size(self):
        self.assertEqual(config.PAGE_SIZE, 20)
        for number in range(1, 22):
            models.add_book("Book %d" % number, "Author %d" % number)
        _, first = server.dispatch("GET", "/books")
        _, second = server.dispatch("GET", "/books?page=2")
        self.assertEqual(len(first), config.PAGE_SIZE)
        self.assertEqual([book["id"] for book in first], list(range(1, 21)))
        self.assertEqual(second, [{"id": 21, "title": "Book 21", "author": "Author 21"}])

    def test_page_past_the_end_is_empty_list(self):
        models.add_book("Dune", "Frank Herbert")
        status, data = server.dispatch("GET", "/books?page=5")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_bad_page_is_400(self):
        for target in ("/books?page=x", "/books?page=0"):
            status, data = server.dispatch("GET", target)
            self.assertEqual(status, 400)
            self.assertIn("error", data)

    def test_books_route_is_in_route_table(self):
        self.assertIn(("GET", "/books", routes.list_books), routes.ROUTES)


if __name__ == "__main__":
    unittest.main()
