import unittest

from shelf import config, models, routes


class TestPostMember(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_adds_member(self):
        status, data = routes.post_member({"name": "Ada"}, {})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"id": 1, "name": "Ada"})

    def test_rejects_empty_or_long_name(self):
        cases = [
            {"name": ""},
            {"name": "x" * (config.MAX_NAME_LENGTH + 1)},
        ]
        for body in cases:
            with self.subTest(body=body):
                status, _ = routes.post_member(body, {})
                self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
