import unittest

from shelf import cli, config, models, server


class TestDamagedBooks(unittest.TestCase):
    def setUp(self):
        models.reset()

    def make_loan(self):
        _, book = server.dispatch("POST", "/books", {"title": "Dune", "author": "Herbert"})
        _, member = server.dispatch("POST", "/members", {"name": "Ada"})
        server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]})
        return book, member

    def test_damage_return_blocks_lending_and_repair(self):
        book, member = self.make_loan()
        status, returned = server.dispatch("POST", "/returns", {"book_id": book["id"], "damage": "  torn cover  "})
        self.assertEqual(status, 200)
        self.assertEqual(returned, {"book_id": book["id"], "member_id": member["id"]})
        self.assertEqual(server.dispatch("GET", "/books")[1][0]["damage"], "torn cover")
        self.assertEqual(server.dispatch("POST", "/loans", {"book_id": book["id"], "member_id": member["id"]}), (409, {"error": "the book is damaged"}))
        self.assertEqual(server.dispatch("GET", "/books/damaged")[0], 200)
        status, repaired = server.dispatch("POST", "/books/repair", {"id": book["id"]})
        self.assertEqual(status, 200)
        self.assertIsNone(repaired["damage"])

    def test_invalid_damage(self):
        book, _ = self.make_loan()
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"], "damage": " "}), (400, {"error": "damage must be a short text"}))
        config.MAX_DAMAGE_LENGTH = 3
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": book["id"], "damage": "long"}), (400, {"error": "damage must be a short text"}))

    def test_cli_damage_and_repair_commands(self):
        book, _ = self.make_loan()
        server.dispatch("POST", "/returns", {"book_id": book["id"], "damage": "scratch"})
        import io
        out = io.StringIO()
        self.assertEqual(cli.main(["damaged"], out), 0)
        self.assertIn("(damaged)", out.getvalue())
        out = io.StringIO()
        self.assertEqual(cli.main(["repair", str(book["id"])], out), 0)
        self.assertIn("repaired book", out.getvalue())


if __name__ == "__main__":
    unittest.main()
