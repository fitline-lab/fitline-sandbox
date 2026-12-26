import json
import threading
import unittest
import urllib.request

from shelf import config, models, server


class TestListBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def add_books(self, count):
        return [models.add_book("Title %d" % i, "Author %d" % i) for i in range(1, count + 1)]

    def test_empty_list_is_200(self):
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_books_have_id_title_author(self):
        self.add_books(2)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(data, [
            {"id": 1, "title": "Title 1", "author": "Author 1"},
            {"id": 2, "title": "Title 2", "author": "Author 2"},
        ])

    def test_first_page_holds_page_size_books(self):
        self.add_books(config.PAGE_SIZE + 5)
        status, data = server.dispatch("GET", "/books")
        self.assertEqual(status, 200)
        self.assertEqual(len(data), config.PAGE_SIZE)
        self.assertEqual(data[-1]["id"], config.PAGE_SIZE)

    def test_page_2_gives_the_second_page(self):
        self.add_books(config.PAGE_SIZE + 5)
        status, data = server.dispatch("GET", "/books?page=2")
        self.assertEqual(status, 200)
        self.assertEqual([b["id"] for b in data], list(range(config.PAGE_SIZE + 1, config.PAGE_SIZE + 6)))

    def test_page_past_the_end_is_empty(self):
        self.add_books(3)
        status, data = server.dispatch("GET", "/books?page=5")
        self.assertEqual(status, 200)
        self.assertEqual(data, [])

    def test_bad_page_is_400(self):
        for target in ("/books?page=x", "/books?page=0", "/books?page=-1"):
            status, data = server.dispatch("GET", target)
            self.assertEqual(status, 400, target)
            self.assertIn("error", data)

    def test_http_answers_json_list(self):
        self.add_books(1)
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/books" % httpd.server_address[1]
        with urllib.request.urlopen(url, timeout=5) as answer:
            self.assertEqual(answer.status, 200)
            self.assertEqual(json.loads(answer.read()), [{"id": 1, "title": "Title 1", "author": "Author 1"}])


if __name__ == "__main__":
    unittest.main()
