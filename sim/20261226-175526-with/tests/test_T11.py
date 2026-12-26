import io
import unittest

from shelf import cli, models


class TestMembersCommand(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lists_members_with_two_spaces_after_id(self):
        models.add_member("Ada Lovelace")
        models.add_member("Grace Hopper")
        output = io.StringIO()

        status = cli.main(["members"], output)

        self.assertEqual(status, 0)
        self.assertEqual(output.getvalue(), "1  Ada Lovelace\n2  Grace Hopper\n")

    def test_help_text(self):
        self.assertEqual(cli.COMMANDS["members"][1], "list the members")


if __name__ == "__main__":
    unittest.main()
