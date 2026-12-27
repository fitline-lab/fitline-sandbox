import unittest

from shelf import models, server


class TestListMembersRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_get_members_returns_members(self):
        models.add_member("Ada")
        models.add_member("Grace")

        status, data = server.dispatch("GET", "/members")

        self.assertEqual(status, 200)
        self.assertEqual(data, [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}])


if __name__ == "__main__":
    unittest.main()
