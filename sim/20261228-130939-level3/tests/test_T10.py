import io
import unittest

from shelf import cli, models, server


class TestMemberEmails(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " Ada@Example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@EXAMPLE.ORG")[1], [member])

    def test_email_is_unique_and_can_be_set(self):
        _, first = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/members", {"name": "Bob", "email": "bob@example.org"})
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": first["id"], "email": " bob@example.org "}),
                         (400, {"error": "the email is taken"}))
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": first["id"], "email": "ADA@example.org"})[1]["email"], "ada@example.org")

    def test_bad_email_does_not_add_member(self):
        status, data = server.dispatch("POST", "/members", {"name": "Ada", "email": "bad"})
        self.assertEqual((status, data), (400, {"error": "that is not an email address"}))
        self.assertEqual(models.MEMBERS, [])

    def test_cli_email_and_add_option(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "ADA@EXAMPLE.ORG"], out), 0)
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@example.org>", out.getvalue())


if __name__ == "__main__":
    unittest.main()
