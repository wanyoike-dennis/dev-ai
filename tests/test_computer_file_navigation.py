import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mydev.computer import Computer


class TestComputerFileNavigation(unittest.TestCase):

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temporary.name)
        self.target = self.workspace / "nested" / "practice.py"
        self.target.parent.mkdir()
        self.target.write_text("", encoding="utf-8")
        self.computer = Computer.__new__(Computer)

    def tearDown(self):
        self.temporary.cleanup()

    def test_opens_exact_absolute_target_through_vscode_cli(self):
        with (
            patch.object(self.computer, "focus_vscode", return_value=True),
            patch("mydev.computer.shutil.which", return_value="code"),
            patch("mydev.computer.subprocess.run") as run,
            patch("mydev.computer.time.sleep"),
            patch(
                "mydev.computer.pygetwindow.getActiveWindow",
                return_value=SimpleNamespace(
                    title="practice.py - workspace - Visual Studio Code"
                ),
            ),
            patch.object(self.computer, "_ensure_stream_editor_focus"),
            patch("mydev.computer.pyautogui.hotkey") as hotkey,
            patch("mydev.computer.pyautogui.press") as press,
        ):
            self.computer.prepare_file_for_stream(
                "nested/practice.py",
                exists=True,
                workspace=self.workspace,
            )

        args = run.call_args.args[0]
        self.assertEqual(args[0], "code")
        self.assertEqual(args[1:3], ["--reuse-window", "--goto"])
        self.assertEqual(args[3], f"{self.target.resolve()}:1:1")
        self.assertTrue(run.call_args.kwargs["check"])
        hotkey.assert_called_once_with("ctrl", "a")
        press.assert_called_once_with("backspace")


    def test_waits_for_vscode_title_to_switch_to_requested_file(self):
        self.computer._stream_expected_file = "practice.py"
        self.computer._stream_expected_workspace = self.workspace.name.lower()

        windows = [
            SimpleNamespace(
                title="other.py - workspace - Visual Studio Code"
            ),
            SimpleNamespace(
                title=f"practice.py - {self.workspace.name} - Visual Studio Code"
            ),
        ]

        with (
            patch(
                "mydev.computer.pygetwindow.getActiveWindow",
                side_effect=windows,
            ) as active_window,
            patch("mydev.computer.time.monotonic", side_effect=[0.0, 0.1]),
            patch("mydev.computer.time.sleep") as sleep,
        ):
            self.computer._wait_for_stream_editor_focus(
                timeout=5.0,
                interval=0.2,
            )

        self.assertEqual(active_window.call_count, 2)
        sleep.assert_called_once_with(0.2)

    def test_does_not_accept_a_different_active_file_after_timeout(self):
        self.computer._stream_expected_file = "practice.py"
        self.computer._stream_expected_workspace = self.workspace.name.lower()

        with (
            patch(
                "mydev.computer.pygetwindow.getActiveWindow",
                return_value=SimpleNamespace(
                    title="other.py - workspace - Visual Studio Code"
                ),
            ),
            patch("mydev.computer.time.monotonic", side_effect=[0.0, 0.6]),
            patch("mydev.computer.time.sleep"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "did not confirm the target file",
            ):
                self.computer._wait_for_stream_editor_focus(timeout=0.5)

    def test_does_not_open_a_missing_or_untitled_target(self):
        with (
            patch.object(self.computer, "focus_vscode") as focus,
            patch("mydev.computer.subprocess.run") as run,
        ):
            with self.assertRaises(FileNotFoundError):
                self.computer.prepare_file_for_stream(
                    "missing.py",
                    exists=False,
                    workspace=self.workspace,
                )

        focus.assert_not_called()
        run.assert_not_called()

    def test_refuses_when_vscode_cli_is_unavailable(self):
        with (
            patch.object(self.computer, "focus_vscode", return_value=True),
            patch("mydev.computer.shutil.which", return_value=None),
            patch("mydev.computer.subprocess.run") as run,
        ):
            with self.assertRaisesRegex(RuntimeError, "not available on PATH"):
                self.computer.prepare_file_for_stream(
                    "nested/practice.py",
                    exists=True,
                    workspace=self.workspace,
                )

        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
