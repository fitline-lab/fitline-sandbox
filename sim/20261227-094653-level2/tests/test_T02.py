import unittest

from shelf import config, models


class TestMemberModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_member_assigns_sequential_ids(self):
        first = models.add_member("Ada")
        second = models.add_member("Grace")

        self.assertEqual(first, models.Member(1, "Ada"))
        self.assertEqual(second, models.Member(2, "Grace"))
        self.assertEqual(models.MEMBERS, [first, second])

    def test_reset_clears_members(self):
        models.add_member("Ada")

        models.reset()

        self.assertEqual(models.MEMBERS, [])

    def test_empty_name_is_invalid(self):
        with self.assertRaises(ValueError):
            models.add_member("")

    def test_name_over_maximum_length_is_invalid(self):
        with self.assertRaises(ValueError):
            models.add_member("x" * (config.MAX_NAME_LENGTH + 1))


if __name__ == "__main__":
    unittest.main()
