import unittest

from shelf import models, server


class TestLoansRoute(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_lend_book(self):
        status, data = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual(status, 201)
        self.assertEqual(data, {"book_id": 1, "member_id": 2})

    def test_book_cannot_be_lent_twice(self):
        body = {"book_id": 1, "member_id": 2}
        self.assertEqual(server.dispatch("POST", "/loans", body)[0], 201)
        status, data = server.dispatch(
            "POST", "/loans", {"book_id": 1, "member_id": 3}
        )
        self.assertEqual(status, 409)
        self.assertEqual(data, {"error": "book is already out"})


if __name__ == "__main__":
    unittest.main()
