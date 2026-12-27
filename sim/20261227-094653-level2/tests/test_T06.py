import json
import threading
import unittest
import urllib.error
import urllib.request

from shelf import config, models, routes, server


class TestCreateMember(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_creates_member(self):
        status, data = server.dispatch("POST", "/members", {"name": "Ada"})
        self.assertEqual((status, data), (201, {"id": 1, "name": "Ada"}))

    def test_bad_names_are_rejected(self):
        for body in (
            {"name": ""},
            {"name": "x" * (config.MAX_NAME_LENGTH + 1)},
            {"name": None},
            {},
            None,
        ):
            status, data = server.dispatch("POST", "/members", body)
            self.assertEqual(status, 400)
            self.assertIn("error", data)

    def test_route_is_in_table(self):
        self.assertIn(("POST", "/members", routes.create_member), routes.ROUTES)

    def test_http_post_member(self):
        httpd = server.make_server("127.0.0.1", 0)
        threading.Thread(target=httpd.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        request = urllib.request.Request(
            "http://127.0.0.1:%d/members" % httpd.server_address[1],
            data=json.dumps({"name": "Grace"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 201)
            self.assertEqual(json.loads(response.read()), {"id": 1, "name": "Grace"})


if __name__ == "__main__":
    unittest.main()
