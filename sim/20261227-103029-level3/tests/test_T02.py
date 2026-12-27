import unittest

from shelf import config, models


class TestMemberModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_add_member(self):
        member = models.add_member("Ada")

        self.assertEqual(member, models.Member(1, "Ada"))
        self.assertEqual(models.MEMBERS, [member])

    def test_member_ids_restart_after_reset(self):
        models.add_member("Ada")
        models.reset()

        self.assertEqual(models.add_member("Grace").id, 1)

    def test_name_must_not_be_empty(self):
        with self.assertRaises(ValueError):
            models.add_member("")

    def test_name_must_not_exceed_maximum_length(self):
        models.add_member("x" * config.MAX_NAME_LENGTH)

        with self.assertRaises(ValueError):
            models.add_member("x" * (config.MAX_NAME_LENGTH + 1))


if __name__ == "__main__":
    unittest.main()
