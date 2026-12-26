import unittest

from shelf import models, routes


class TestPostReturns(unittest.TestCase):
    def setUp(self):
        models.reset()
        models.add_book("Dune", "Frank Herbert")
        models.add_member("Alice")

    def test_returns_book_and_ends_loan(self):
        models.borrow(1, 1)

        status, data = routes.post_returns({"book_id": 1}, {})

        self.assertEqual(status, 200)
        self.assertEqual(data, {"book_id": 1, "member_id": 1})
        self.assertEqual(models.LOANS, [])

    def test_returns_404_when_book_is_not_out(self):
        status, data = routes.post_returns({"book_id": 1}, {})

        self.assertEqual(status, 404)
        self.assertEqual(data, {"error": "book is not out"})


if __name__ == "__main__":
    unittest.main()
