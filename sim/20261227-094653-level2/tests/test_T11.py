import io
import unittest

from shelf import cli, models


class TestMembersCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lists_members_with_id_and_name(self):
        models.add_member("Ada")
        models.add_member("Grace")
        output = io.StringIO()

        self.assertEqual(cli.main(["members"], output), 0)
        self.assertEqual(output.getvalue(), "1  Ada\n2  Grace\n")


if __name__ == "__main__":
    unittest.main()
