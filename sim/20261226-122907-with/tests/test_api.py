import json
import threading
import unittest
import urllib.error
import urllib.request

from shelf import models, server


class TestAPI(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_unknown_path_is_404(self):
        status, data = server.dispatch("GET", "/nothing")
        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "not found"})

    def test_http_answers_json(self):
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        url = "http://127.0.0.1:%d/nothing" % httpd.server_address[1]
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(url, timeout=5)
        self.assertEqual(caught.exception.code, 404)
        self.assertEqual(json.loads(caught.exception.read()), {"error": "not found"})
        caught.exception.close()


if __name__ == "__main__":
    unittest.main()
