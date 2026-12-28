import io
import unittest

from shelf import cli, models, server


class TestMemberEmails(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_and_filter_member_email(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  ADA@example.org "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@EXAMPLE.ORG")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@example.org"})
        for email in ("bad", "a b@example.org", "other@example.org"):
            status, data = server.dispatch("POST", "/members/email", {"id": 1, "email": email})
            if email == "other@example.org":
                self.assertEqual((status, data), (200, {"id": 1, "name": "Ada", "email": email}))
            else:
                self.assertEqual(status, 400)
        server.dispatch("POST", "/members", {"name": "Bob", "email": "b@example.org"})
        self.assertEqual(server.dispatch("POST", "/members/email", {
            "id": 2, "email": "OTHER@example.org"}), (400, {"error": "the email is taken"}))

    def test_cli_email_and_member_display(self):
        output = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "ADA@EXAMPLE.ORG"], output), 0)
        cli.main(["members"], output)
        self.assertIn("1  Ada Lovelace <ada@example.org>", output.getvalue())

