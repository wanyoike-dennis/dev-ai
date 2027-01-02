import ast
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_DIR = ROOT / "mydev"
FORBIDDEN_MODULES = {"pyperclip", "clipboard", "win32clipboard"}
FORBIDDEN_CALL_NAMES = {"paste", "paste_clipboard", "paste_from_clipboard"}


class TestKeyboardOnlyOperatingRules(unittest.TestCase):
    def test_clipboard_dependency_is_not_installed(self):
        requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
        self.assertNotRegex(
            requirements,
            re.compile(r"(?im)^\s*(?:pyperclip|clipboard|pywin32clipboard)(?:\s|[<=>!~]|$)"),
        )

    def test_production_modules_do_not_import_or_call_clipboard_apis(self):
        violations = []
        for path in sorted(PRODUCTION_DIR.rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.split(".", 1)[0].lower() in FORBIDDEN_MODULES:
                            violations.append(f"{path}:{node.lineno}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    module = (node.module or "").split(".", 1)[0].lower()
                    if module in FORBIDDEN_MODULES:
                        violations.append(f"{path}:{node.lineno}: from {node.module} import ...")
                elif isinstance(node, ast.Call):
                    function = node.func
                    name = function.attr.lower() if isinstance(function, ast.Attribute) else (
                        function.id.lower() if isinstance(function, ast.Name) else ""
                    )
                    if name in FORBIDDEN_CALL_NAMES:
                        violations.append(f"{path}:{node.lineno}: call to {name}()")
                    if name == "hotkey":
                        keys = [
                            arg.value.lower()
                            for arg in node.args
                            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                        ]
                        if "v" in keys and any(key in {"ctrl", "control", "cmd", "command"} for key in keys):
                            violations.append(f"{path}:{node.lineno}: paste shortcut via hotkey()")

        self.assertEqual(violations, [], "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
