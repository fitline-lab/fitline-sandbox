import io
import unittest

from shelf import cli, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_create_normalizes_and_lists_email(self):
        status, member = server.dispatch("POST", "/members", {"name": "Ada", "email": " ADA@EXAMPLE.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_bad_and_taken_email(self):
        self.assertEqual(server.dispatch("POST", "/members", {"name": "A", "email": "bad"})[1],
                         {"error": "that is not an email address"})
        server.dispatch("POST", "/members", {"name": "A", "email": "a@example.org"})
        result = server.dispatch("POST", "/members", {"name": "B", "email": "A@EXAMPLE.ORG"})
        self.assertEqual(result, (400, {"error": "the email is taken"}))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        _, first = server.dispatch("POST", "/members", {"name": "A"})
        server.dispatch("POST", "/members", {"name": "B", "email": "b@example.org"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": first["id"], "email": " A@EXAMPLE.ORG "})[1]["email"], "a@example.org")
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": 99, "email": "a@b.com"})[0], 404)

    def test_cli_email(self):
        output = io.StringIO()
        cli.main(["add-member", "Ada", "Lovelace", "--email", "ada@example.org"], output)
        cli.main(["members"], output)
        cli.main(["email", "1", "ADA@EXAMPLE.ORG"], output)
        self.assertIn("1  Ada Lovelace <ada@example.org>", output.getvalue())
        self.assertIn("member 1 has email ada@example.org", output.getvalue())

