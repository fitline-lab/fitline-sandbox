import unittest

from shelf import config, models


class TestMemberModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_member(self):
        member = models.add_member("Ada")
        self.assertEqual((member.id, member.name), (1, "Ada"))
        self.assertEqual(models.MEMBERS, [member])

    def test_name_too_long(self):
        with self.assertRaises(ValueError):
            models.add_member("x" * (config.MAX_NAME_LENGTH + 1))

    def test_empty_name(self):
        with self.assertRaises(ValueError):
            models.add_member("")


if __name__ == "__main__":
    unittest.main()
