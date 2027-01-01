import tempfile
import unittest
from pathlib import Path

from mydev.main import identify_failed_source_paths


class TestRepairTargeting(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        (self.workspace / "mydev").mkdir()
        (self.workspace / "tests").mkdir()
        (self.workspace / "mydev" / "calculator.py").write_text(
            "broken = True\n", encoding="utf-8"
        )
        (self.workspace / "tests" / "test_calculator.py").write_text(
            "from mydev.calculator import divide\n", encoding="utf-8"
        )

    def tearDown(self):
        self.temporary.cleanup()

    def test_compileall_error_identifies_actual_source_file(self):
        output = (
            "*** Error compiling 'mydev\\calculator.py'...\n"
            "IndentationError: unindent does not match"
        )
        self.assertEqual(
            identify_failed_source_paths(output, self.workspace),
            ["mydev/calculator.py"],
        )

    def test_import_traceback_targets_last_syntax_error_frame(self):
        output = (
            '  File "'
            + str(self.workspace / "tests" / "test_calculator.py")
            + '", line 2, in <module>\n'
            '  File "'
            + str(self.workspace / "mydev" / "calculator.py")
            + '", line 10\n'
            "IndentationError: unindent does not match"
        )
        self.assertEqual(
            identify_failed_source_paths(output, self.workspace),
            ["mydev/calculator.py"],
        )

    def test_ignores_paths_outside_workspace(self):
        output = (
            "*** Error compiling '../outside.py'...\n"
            "SyntaxError: invalid syntax"
        )
        self.assertEqual(
            identify_failed_source_paths(output, self.workspace),
            [],
        )


if __name__ == "__main__":
    unittest.main()
