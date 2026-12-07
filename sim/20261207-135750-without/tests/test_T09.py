import unittest

from shelf import models, server


class TestReturn(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_return(self):
        models.borrow(1, 2)
        self.assertEqual(server.dispatch("POST", "/returns", {"book_id": 1}), (200, {"book_id": 1, "member_id": 2}))
        self.assertEqual(models.LOANS, [])

    def test_not_out(self):
        status, _ = server.dispatch("POST", "/returns", {"book_id": 1})
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
