import unittest

from shelf import config, models


class TestMembers(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_member_assigns_id_and_stores_member(self):
        member = models.add_member("Ada")

        self.assertEqual(member, models.Member(1, "Ada"))
        self.assertEqual(models.MEMBERS, [member])

    def test_name_longer_than_limit_raises_value_error(self):
        with self.assertRaises(ValueError):
            models.add_member("x" * (config.MAX_NAME_LENGTH + 1))


if __name__ == "__main__":
    unittest.main()
