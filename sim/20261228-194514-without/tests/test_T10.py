import io
import unittest

from shelf import cli, config, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_listed(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  Ada@Example.ORG "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        for email in ("bad", "a @x", "x@y@z", "@x", "x@", "x" * (config.MAX_EMAIL_LENGTH + 1)):
            status, answer = server.dispatch("POST", "/members", {"name": "X", "email": email})
            self.assertEqual((status, answer), (400, {"error": "that is not an email address"}))
        self.assertEqual(server.dispatch("POST", "/members", {"name": "X", "email": " A@X "})[1],
                         {"error": "the email is taken"})
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        _, bob = server.dispatch("POST", "/members", {"name": "Bob", "email": "b@x"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": 99, "email": "a@x"})[0], 404)
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": ada["id"], "email": " B@X "})[1],
                         {"error": "the email is taken"})
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": ada["id"], "email": " A@X "})[1]["email"], "a@x")

    def test_cli_email_options_and_display(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "Ada@X"], out), 0)
        self.assertEqual(cli.main(["members"], out), 0)
        self.assertIn("1  Ada Lovelace <ada@x>", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@x"], out), 0)
        self.assertIn("member 1 has email new@x", out.getvalue())


if __name__ == "__main__":
    unittest.main()
