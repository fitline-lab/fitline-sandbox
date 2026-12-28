import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_email_is_normalized_and_listed(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": " Ada@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members", {"email": "ADA@EXAMPLE.ORG"})[1], [member])

    def test_email_validation_and_taken(self):
        self.assertEqual(server.dispatch("POST", "/members", {"name": "A", "email": "bad"})[1],
                         {"error": "that is not an email address"})
        server.dispatch("POST", "/members", {"name": "A", "email": "a@x"})
        self.assertEqual(server.dispatch("POST", "/members", {"name": "B", "email": "A@X"})[1],
                         {"error": "the email is taken"})

    def test_set_email(self):
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        status, result = server.dispatch("POST", "/members/email", {"id": member["id"], "email": "A@X"})
        self.assertEqual(status, 200)
        self.assertEqual(result["email"], "a@x")

    def test_cli_email_option_and_command(self):
        output = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "A@X"], output), 0)
        self.assertEqual(cli.main(["members"], output), 0)
        self.assertIn("1  Ada Lovelace <a@x>", output.getvalue())
        output = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@x"], output), 0)
        self.assertIn("member 1 has email new@x", output.getvalue())
