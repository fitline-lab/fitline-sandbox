import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_filterable(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " Ada@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        for email in ("bad", "a x@y", "b@@y", " a@x "):
            status, data = server.dispatch("POST", "/members", {"name": "Other", "email": email})
            self.assertEqual((status, data["error"]), (400, "the email is taken" if email == " a@x " else "that is not an email address"))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_update_email(self):
        _, first = server.dispatch("POST", "/members", {"name": "Ada"})
        _, second = server.dispatch("POST", "/members", {"name": "Grace", "email": "g@example.org"})
        status, member = server.dispatch("POST", "/members/email", {"id": first["id"], "email": " A@EXAMPLE.ORG "})
        self.assertEqual((status, member["email"]), (200, "a@example.org"))
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": second["id"], "email": "a@example.org"})[1], {"error": "the email is taken"})

    def test_cli_email_options_and_listing(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "Ada@Example.org"], out), 0)
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@example.org>", out.getvalue())

