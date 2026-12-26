import json
import threading
import unittest
import urllib.request

from shelf import config, models, routes, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_books(self, count):
        for number in range(1, count + 1):
            models.add_book("Title %d" % number, "Author %d" % number)

    def test_get_books_route_is_registered(self):
        self.assertIn(("GET", "/books", routes.list_books), routes.ROUTES)

    def test_empty_library_gives_empty_list(self):
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_books_come_as_dicts(self):
        self.add_books(1)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [{"id": 1, "title": "Title 1", "author": "Author 1"}])

    def test_first_page_is_default(self):
        self.add_books(config.PAGE_SIZE + 5)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in data], list(range(1, config.PAGE_SIZE + 1)))

    def test_page_size_is_twenty(self):
        self.assertEqual(config.PAGE_SIZE, 20)

    def test_second_page(self):
        self.add_books(config.PAGE_SIZE + 5)
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual(status, 200)
        self.assertEqual([book["id"] for book in data], list(range(config.PAGE_SIZE + 1, config.PAGE_SIZE + 6)))

    def test_page_past_the_end_is_empty(self):
        self.add_books(3)
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_query_string_in_target(self):
        self.add_books(config.PAGE_SIZE + 1)
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual([book["id"] for book in data], [config.PAGE_SIZE + 1])

    def test_bad_page_is_400(self):
        for page in ["x", "1.5"]:
            status, data = server.dispatch("GET", "/books?page=" + page)
            self.assertEqual(status, 400, page)
            self.assertIn("error", data)

    def test_page_below_one_is_400(self):
        for page in ["0", "-1"]:
            status, data = server.dispatch("GET", "/books?page=" + page)
            self.assertEqual(status, 400, page)
            self.assertIn("error", data)

    def test_http_get_books(self):
        self.add_books(2)
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/books?page=1" % httpd.server_address[1]
        with urllib.request.urlopen(url, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), [
                {"id": 1, "title": "Title 1", "author": "Author 1"},
                {"id": 2, "title": "Title 2", "author": "Author 2"},
            ])


if __name__ == "__main__":
    unittest.main()
