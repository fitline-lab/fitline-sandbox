import unittest

from shelf import config, models, server


class TestCreateMemberRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_creates_member(self):
        status, data = server.dispatch("POST", "/members", {"name": "Ada"})

        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "name": "Ada"})

    def test_rejects_empty_name(self):
        status, data = server.dispatch("POST", "/members", {"name": ""})

        self.assertEqual(status, 400)

    def test_rejects_name_longer_than_maximum(self):
        status, data = server.dispatch(
            "POST",
            "/members",
            {"name": "x" * (config.MAX_NAME_LENGTH + 1)},
        )

        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
