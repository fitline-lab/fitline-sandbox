import unittest

from shelf import models, routes, server


class TestListMembers(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lists_members_as_objects(self):
        models.add_member("Ada")
        models.add_member("Grace")

        status, data = server.dispatch("GET", "/members")

        self.assertEqual(status, 200)
        self.assertEqual(data, [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Grace"}])

    def test_empty_list(self):
        self.assertEqual(server.dispatch("GET", "/members"), (200, []))

    def test_route_is_in_table(self):
        self.assertIn(("GET", "/members", routes.list_members), routes.ROUTES)


if __name__ == "__main__":
    unittest.main()
