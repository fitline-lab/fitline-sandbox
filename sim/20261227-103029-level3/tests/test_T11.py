import io
import unittest

from shelf import cli, models


class TestMembersCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def run_members(self):
        out = io.StringIO()
        code = cli.main(["members"], out)
        return code, out.getvalue()

    def test_members_is_in_command_table_with_help(self):
        self.assertIn("members", cli.COMMANDS)
        _, text = cli.COMMANDS["members"]
        self.assertEqual(text, "list the members")

    def test_lists_each_member_as_id_two_spaces_name(self):
        models.add_member("Ada")
        models.add_member("Grace Hopper")
        code, text = self.run_members()
        self.assertEqual(code, 0)
        self.assertEqual(text, "1  Ada\n2  Grace Hopper\n")

    def test_prints_nothing_when_there_are_no_members(self):
        code, text = self.run_members()
        self.assertEqual(code, 0)
        self.assertEqual(text, "")


if __name__ == "__main__":
    unittest.main()
