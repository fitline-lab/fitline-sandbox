import io
import unittest

from shelf import cli, config, models, server


class TestMemberEmail(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_member_email_is_normalized_and_listed(self):
        status, member = server.dispatch("POST", "/members", {
            "name": "Ada", "email": "  ADA@Example.org  "})
        self.assertEqual(status, 201)
        self.assertEqual(member["email"], "ada@example.org")
        self.assertEqual(server.dispatch("GET", "/members?email=ADA@example.org")[1], [member])

    def test_email_validation_and_uniqueness(self):
        server.dispatch("POST", "/members", {"name": "Ada", "email": "a@x"})
        for email in ("bad", "a@x"):
            status, data = server.dispatch("POST", "/members", {"name": "Bob", "email": email})
            self.assertEqual(status, 400)
            self.assertIn(data["error"], ("that is not an email address", "the email is taken"))
        self.assertEqual(len(models.MEMBERS), 1)

    def test_set_email(self):
        _, ada = server.dispatch("POST", "/members", {"name": "Ada"})
        status, member = server.dispatch("POST", "/members/email", {"id": ada["id"], "email": "A@X"})
        self.assertEqual(status, 200)
        self.assertEqual(member["email"], "a@x")
        self.assertEqual(server.dispatch("POST", "/members/email", {"id": 99, "email": "a@x"})[0], 404)

    def test_email_commands(self):
        out = io.StringIO()
        self.assertEqual(cli.main(["add-member", "Ada", "Lovelace", "--email", "ADA@X"], out), 0)
        listing = io.StringIO()
        cli.main(["members"], listing)
        self.assertIn("1  Ada Lovelace <ada@x>", listing.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["email", "1", "new@x"], out), 0)
        self.assertEqual(out.getvalue().strip(), "member 1 has email new@x")

    def test_email_length_setting_is_read_when_used(self):
        old = config.MAX_EMAIL_LENGTH
        try:
            config.MAX_EMAIL_LENGTH = 3
            status, data = server.dispatch("POST", "/members", {"name": "Ada", "email": "a@xy"})
            self.assertEqual((status, data["error"]), (400, "that is not an email address"))
        finally:
            config.MAX_EMAIL_LENGTH = old
