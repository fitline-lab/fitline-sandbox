import unittest

from shelf import config, models


class TestMemberModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_member_assigns_ids_and_reset_clears_members(self):
        first = models.add_member("Ada")
        second = models.add_member("Grace")

        self.assertEqual(first, models.Member(1, "Ada"))
        self.assertEqual(second, models.Member(2, "Grace"))
        self.assertEqual(models.MEMBERS, [first, second])

        models.reset()
        self.assertEqual(models.MEMBERS, [])
        self.assertEqual(models.add_member("Marie").id, 1)

    def test_empty_or_too_long_name_is_rejected(self):
        with self.assertRaises(ValueError):
            models.add_member("")
        with self.assertRaises(ValueError):
            models.add_member("x" * (config.MAX_NAME_LENGTH + 1))


if __name__ == "__main__":
    unittest.main()
