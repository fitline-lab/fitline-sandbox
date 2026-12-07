import unittest

from shelf import config, models, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_empty(self):
        self.assertEqual(server.dispatch("GET", "/books"), (200, []))

    def test_pages(self):
        for i in range(config.PAGE_SIZE + 1):
            models.add_book("Book %d" % i, "Someone")
        status, first = server.dispatch("GET", "/books")
        self.assertEqual((status, len(first)), (200, config.PAGE_SIZE))
        status, second = server.dispatch("GET", "/books?page=2")
        self.assertEqual(second, [{"id": config.PAGE_SIZE + 1, "title": "Book %d" % config.PAGE_SIZE, "author": "Someone"}])


if __name__ == "__main__":
    unittest.main()
