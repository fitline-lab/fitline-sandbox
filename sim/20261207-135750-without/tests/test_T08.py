import unittest

from shelf import models, server


class TestBorrow(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_borrow(self):
        status, loan = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        self.assertEqual((status, loan), (201, {"book_id": 1, "member_id": 2}))

    def test_already_out(self):
        server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 2})
        status, _ = server.dispatch("POST", "/loans", {"book_id": 1, "member_id": 3})
        self.assertEqual(status, 409)


if __name__ == "__main__":
    unittest.main()
