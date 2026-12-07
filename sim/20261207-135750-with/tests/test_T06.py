import unittest

from shelf import models, server


class TestAddMember(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add(self):
        self.assertEqual(server.dispatch("POST", "/members", {"name": "Ada"}), (201, {"id": 1, "name": "Ada"}))

    def test_bad_name(self):
        status, _ = server.dispatch("POST", "/members", {"name": ""})
        self.assertEqual(status, 400)
        self.assertEqual(models.MEMBERS, [])


if __name__ == "__main__":
    unittest.main()
