import unittest

from shelf import models, server


class TestListMembers(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_members_have_id_and_name(self):
        models.add_member("Alice")
        models.add_member("Bob")

        status, data = server.dispatch("GET", "/members")

        self.assertEqual(status, 200)
        self.assertEqual(data, [
            {"id": 1, "name": "Alice"},
            {"id": 2, "name": "Bob"},
        ])


if __name__ == "__main__":
    unittest.main()
