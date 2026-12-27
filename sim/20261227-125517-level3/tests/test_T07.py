import unittest

from shelf import models


class TestLoanModel(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_borrow_and_give_back(self):
        loan = models.borrow(1, 2)
        self.assertEqual(models.LOANS, [loan])
        self.assertEqual(models.give_back(1), loan)
        self.assertEqual(models.LOANS, [])

    def test_a_book_is_out_once(self):
        models.borrow(1, 2)
        self.assertIsNone(models.borrow(1, 3))

    def test_give_back_a_book_not_out(self):
        self.assertIsNone(models.give_back(1))


if __name__ == "__main__":
    unittest.main()
