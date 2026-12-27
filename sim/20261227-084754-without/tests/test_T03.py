import unittest

from shelf import config, models, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_no_books_is_empty_list(self):
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_lists_books_as_objects(self):
        models.add_book("Dune", "Frank Herbert")
        models.add_book("Emma", "Jane Austen")
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [
            {"id": 1, "title": "Dune", "author": "Frank Herbert"},
            {"id": 2, "title": "Emma", "author": "Jane Austen"},
        ])

    def test_first_page_holds_page_size_books(self):
        for n in range(config.PAGE_SIZE + 5):
            models.add_book("Title %d" % n, "Author %d" % n)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(len(data), config.PAGE_SIZE)
        self.assertEqual(data[0]["id"], 1)
        self.assertEqual(data[-1]["id"], config.PAGE_SIZE)

    def test_page_two_gives_the_next_books(self):
        for n in range(config.PAGE_SIZE + 5):
            models.add_book("Title %d" % n, "Author %d" % n)
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in data],
                         list(range(config.PAGE_SIZE + 1, config.PAGE_SIZE + 6)))

    def test_page_past_the_end_is_empty(self):
        models.add_book("Dune", "Frank Herbert")
        status, data = server.dispatch("GET", "/books?page=9")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_bad_page_is_400(self):
        for target in ("/books?page=x", "/books?page=0", "/books?page=-1"):
            status, data = server.dispatch("GET", target)
            self.assertEqual(status, 400, target)
            self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
