import unittest

from text_utils import is_palindrome


class TestIsPalindrome(unittest.TestCase):
    def test_simple_palindrome(self):
        self.assertTrue(is_palindrome("топот"))

    def test_phrase_with_spaces_and_punctuation(self):
        self.assertTrue(is_palindrome("А роза упала на лапу Азора!"))

    def test_non_palindrome(self):
        self.assertFalse(is_palindrome("питон"))

    def test_empty_string(self):
        self.assertTrue(is_palindrome(""))

    def test_mixed_case(self):
        self.assertTrue(is_palindrome("РаДаР"))
