import unittest

from shelf import models, server


class TestListMembers(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_list(self):
        self.assertEqual(server.dispatch("GET", "/members"), (200, []))
        models.add_member("Ada")
        self.assertEqual(server.dispatch("GET", "/members"), (200, [{"id": 1, "name": "Ada"}]))


if __name__ == "__main__":
    unittest.main()
