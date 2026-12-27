import json
import threading
import unittest
import urllib.request

from shelf import config, models, routes, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_empty_list(self):
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_lists_books_as_objects(self):
        models.add_book("Dune", "Frank Herbert")
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [{"id": 1, "title": "Dune", "author": "Frank Herbert"}])

    def test_first_page_is_page_size(self):
        for n in range(config.PAGE_SIZE + 5):
            models.add_book("Title %d" % n, "Author")
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(len(data), config.PAGE_SIZE)
        self.assertEqual(data[0]["id"], 1)

    def test_second_page(self):
        for n in range(config.PAGE_SIZE + 5):
            models.add_book("Title %d" % n, "Author")
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual(status, 200)
        self.assertEqual(
            [b["id"] for b in data],
            list(range(config.PAGE_SIZE + 1, config.PAGE_SIZE + 6)),
        )

    def test_page_past_the_end_is_empty(self):
        models.add_book("Dune", "Frank Herbert")
        status, data = server.dispatch("GET", "/books?page=9")
        self.assertEqual((status, data), (200, []))

    def test_bad_page_is_400(self):
        for target in ("/books?page=abc", "/books?page=0", "/books?page=-1"):
            status, data = server.dispatch("GET", target)
            self.assertEqual(status, 400, target)
            self.assertIn("error", data)

    def test_route_is_in_table(self):
        self.assertIn(("GET", "/books", routes.list_books), routes.ROUTES)

    def test_http_get_books(self):
        models.add_book("Dune", "Frank Herbert")
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/books" % httpd.server_address[1]
        with urllib.request.urlopen(url, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(
                json.loads(resp.read()),
                [{"id": 1, "title": "Dune", "author": "Frank Herbert"}],
            )


if __name__ == "__main__":
    unittest.main()
