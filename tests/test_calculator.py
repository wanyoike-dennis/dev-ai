import unittest
from mydev.calculator import divide


class TestCalculator(unittest.TestCase):

    def test_division_by_zero(self):
        with self.assertRaises(ZeroDivisionError):
            divide(10, 0)

    def test_normal_division(self):
        self.assertEqual(divide(10, 2), 5)

    def test_decimal_division(self):
        self.assertEqual(divide(5, 2), 2.5)


if __name__ == "__main__":
    unittest.main()
