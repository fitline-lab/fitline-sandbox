import json
import threading
import unittest
import urllib.error
import urllib.request

from shelf import models, routes, server


class TestReturns(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_post_returns_route_is_registered(self):
        self.assertIn(("POST", "/returns", routes.return_book), routes.ROUTES)

    def test_returning_a_book_answers_the_ended_loan(self):
        models.borrow(1, 7)
        status, data = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 200)
        self.assertEqual(data, {"book_id": 1, "member_id": 7})

    def test_returned_book_is_no_longer_out(self):
        models.borrow(1, 7)
        server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertNotIn(1, models.LOANS)

    def test_returned_book_can_be_lent_again(self):
        models.borrow(1, 7)
        server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertIsNotNone(models.borrow(1, 8))

    def test_book_not_out_is_404(self):
        status, data = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 404)
        self.assertIn("error", data)

    def test_second_return_of_same_book_is_404(self):
        models.borrow(1, 7)
        server.dispatch("POST", "/returns", {"book_id": 1})
        status, data = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 404)
        self.assertIn("error", data)

    def test_missing_book_id_is_400(self):
        status, data = server.dispatch("POST", "/returns", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_book_id_must_be_a_number(self):
        for body in [{"book_id": "1"}, {"book_id": True}, {"book_id": None}, {"book_id": 1.5}]:
            status, data = server.dispatch("POST", "/returns", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)

    def test_body_that_is_not_an_object_is_400(self):
        for body in [[1], "1", None]:
            status, data = server.dispatch("POST", "/returns", body)
            self.assertEqual(status, 400, body)
            self.assertIn("error", data)

    def test_http_post_returns(self):
        models.borrow(1, 7)
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/returns" % httpd.server_address[1]
        request = urllib.request.Request(
            url, data=json.dumps({"book_id": 1}).encode(), method="POST",
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"book_id": 1, "member_id": 7})

    def test_http_post_returns_404_when_not_out(self):
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/returns" % httpd.server_address[1]
        request = urllib.request.Request(
            url, data=json.dumps({"book_id": 1}).encode(), method="POST",
            headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(caught.exception.code, 404)
        caught.exception.close()


if __name__ == "__main__":
    unittest.main()
