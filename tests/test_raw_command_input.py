import unittest
from stb_cli.command_input import validate_command

class CommandTextTest(unittest.TestCase):
    def test_valid_and_invalid_text(self):
        for text in (" echo 中文 ", "x" * 65536):
            self.assertEqual(validate_command(text), text)
        for text in ("", " ", "a\nb", "a\t", "x" * 65537):
            with self.assertRaises(RuntimeError):
                validate_command(text)
