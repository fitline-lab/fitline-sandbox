import unittest

from shelf import config, models, server


class TestCreateMember(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_creates_member(self):
        status, data = server.dispatch("POST", "/members", {"name": "Ada Lovelace"})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "name": "Ada Lovelace"})

    def test_rejects_bad_names(self):
        for name in ("", "x" * (config.MAX_NAME_LENGTH + 1)):
            status, data = server.dispatch("POST", "/members", {"name": name})
            self.assertEqual(status, 400)
            self.assertIn("error", data)

    def test_rejects_missing_or_non_string_name(self):
        for body in ({}, {"name": None}, {"name": 42}):
            status, data = server.dispatch("POST", "/members", body)
            self.assertEqual(status, 400)
            self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
