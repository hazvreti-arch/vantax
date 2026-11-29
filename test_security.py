import unittest
from core.security import validate_url, safe_filename

class SecurityTests(unittest.TestCase):
    def test_valid_url(self):
        self.assertEqual(validate_url("https://example.com/watch?v=1"), "https://example.com/watch?v=1")
    def test_reject_localhost(self):
        with self.assertRaises(ValueError):
            validate_url("http://127.0.0.1/admin")
    def test_reject_scheme(self):
        with self.assertRaises(ValueError):
            validate_url("file:///etc/passwd")
    def test_reject_plain_text(self):
        with self.assertRaises(ValueError):
            validate_url("haha")

    def test_reject_whitespace_url(self):
        with self.assertRaises(ValueError):
            validate_url("https://example.com/a b")

    def test_reject_malformed_port(self):
        with self.assertRaises(ValueError):
            validate_url("https://example.com:bad/video")

    def test_filename(self):
        self.assertNotIn("/", safe_filename("../../bad:name"))

if __name__ == "__main__":
    unittest.main()
