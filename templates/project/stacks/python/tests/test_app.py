"""Runs under pytest (CI) and plain unittest: python -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from app import hello  # noqa: E402


class Hello(unittest.TestCase):
    def test_hello(self):
        self.assertEqual(hello("tides"), "hello, tides")


if __name__ == "__main__":
    unittest.main()
