import unittest

from mydev.ai_engine import AIEngine


class TestGeneratedPythonQuality(unittest.TestCase):

    def test_rejects_tabs_in_python_indentation(self):
        source = "def run():\\n\\treturn 1\\n"
        with self.assertRaisesRegex(ValueError, "uses a tab for indentation"):
            AIEngine._validate_generated_content("sample.py", source)

    def test_rejects_non_four_space_python_indentation(self):
        source = "def run():\\n  return 1\\n"
        with self.assertRaisesRegex(ValueError, "four spaces per indentation level"):
            AIEngine._validate_generated_content("sample.py", source)

    def test_accepts_consistent_four_space_indentation(self):
        source = (
            "def run():\\n"
            "    if True:\\n"
            "        return 1\\n"
            "    return 0\\n"
        )
        self.assertIsNone(
            AIEngine._validate_generated_content("sample.py", source)
        )

    def test_rejects_eval_for_dynamic_execution(self):
        source = """
def calculate(left, right, operation):
    return eval(f"{left} {operation} {right}")
"""
        with self.assertRaisesRegex(ValueError, "unsafe dynamic execution"):
            AIEngine._validate_generated_content("calculator.py", source)

    def test_rejects_break_inside_finally(self):
        source = """
def calculator():
    while True:
        try:
            pass
        finally:
            if should_exit():
                break
"""
        with self.assertRaisesRegex(ValueError, "break.*inside a finally block"):
            AIEngine._validate_generated_content("calculator.py", source)

    def test_accepts_explicit_safe_operation_dispatch(self):
        source = """
def calculate(left, right, operation):
    if operation == "+":
        return left + right
    elif operation == "-":
        return left - right
    elif operation == "*":
        return left * right
    elif operation == "/":
        if right == 0:
            raise ValueError("Cannot divide by zero")
        return left / right
    raise ValueError("Unsupported operation")
"""
        self.assertIsNone(
            AIEngine._validate_generated_content("calculator.py", source)
        )



    def test_rejects_python_source_serialized_as_a_string_literal(self):
        source = '"def add(a, b):\\n    return a + b"'
        with self.assertRaisesRegex(ValueError, "serialized as a string"):
            AIEngine._validate_generated_content("calculator.py", source)

if __name__ == "__main__":
    unittest.main()
