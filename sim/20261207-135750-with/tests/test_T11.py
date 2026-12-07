import unittest

import io

from shelf import cli, models


class TestMembersCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_members(self):
        models.add_member("Ada")
        out = io.StringIO()
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertEqual(out.getvalue(), "1  Ada\n")

    def test_listed_in_usage(self):
        out = io.StringIO()
        cli.main([], out)
        self.assertIn("members: list the members", out.getvalue())


if __name__ == "__main__":
    unittest.main()
