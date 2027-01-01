
import random
import shutil
import subprocess
import time
from pathlib import Path

import pyautogui
import pygetwindow
import pyperclip


pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0


class Computer:
    def __init__(self):
        # Slightly slower, natural typing speed
        self.min_char_delay = 0.30
        self.max_char_delay = 0.45

        self.min_space_delay = 0.15
        self.max_space_delay = 0.25

        self.min_line_delay = 0.8
        self.max_line_delay = 1.2

        self.min_tab_delay = 0.30
        self.max_tab_delay = 0.45

        self.min_punctuation_delay = 0.35
        self.max_punctuation_delay = 0.55

        self.min_symbol_delay = 0.25
        self.max_symbol_delay = 0.40

        self.tab_size = 4

        self.screenshot_dir = Path("screenshots")
        self.screenshot_dir.mkdir(exist_ok=True)

    def pause(self, minimum, maximum):
        time.sleep(random.uniform(minimum, maximum))

    def focus_vscode(self, workspace=None):
        windows = [
            window for window in pygetwindow.getAllWindows()
            if "visual studio code" in window.title.lower()
        ]

        if workspace is not None:
            workspace_name = Path(workspace).name.lower()
            windows = [
                window for window in windows
                if workspace_name in window.title.lower()
            ]
            if not windows:
                raise RuntimeError(
                    f"No VS Code window is open for workspace '{workspace_name}'."
                )

        if windows:
            window = windows[0]
            if window.isMinimized:
                window.restore()

            window.activate()
            time.sleep(1)

            pyautogui.hotkey("ctrl", "1")
            time.sleep(0.5)
            return True

        print("VS Code window not found.")
        return False

    def type_character(self, character):
        if character == " ":
            pyautogui.press("space")
            self.pause(self.min_space_delay, self.max_space_delay)
            return

        if character == "\t":
            pyautogui.press("tab")
            self.pause(self.min_tab_delay, self.max_tab_delay)
            return

        pyautogui.write(character)
        self.pause(self.min_char_delay, self.max_char_delay)

        if character in ".,;:!?":
            self.pause(
                self.min_punctuation_delay,
                self.max_punctuation_delay
            )

        elif character in "{}()[]<>\"'`":
            self.pause(
                self.min_symbol_delay,
                self.max_symbol_delay
            )

    def calculate_indentation(self, line):
        indentation = 0
        position = 0

        while position < len(line):
            character = line[position]

            if character == " ":
                indentation += 1
            elif character == "\t":
                indentation += self.tab_size
            else:
                break

            position += 1

        return indentation, position

    def set_line_indentation(self, line, line_index, previous_line):
        """Apply indentation for the legacy non-streaming writer."""
        indentation, content_position = self.calculate_indentation(line)
        if line_index > 0 and indentation > 0:
            self.press("home")
            self.press("home")
            self.hotkey("shift", "end")
            self.press("backspace")
        full_tabs = indentation // self.tab_size
        remaining_spaces = indentation % self.tab_size
        for _ in range(full_tabs):
            self.press("tab")
            self.pause(self.min_tab_delay, self.max_tab_delay)
        for _ in range(remaining_spaces):
            self.press("space")
            self.pause(self.min_space_delay, self.max_space_delay)
        return line[content_position:]

    def type_code(self, code):
        if not self.focus_vscode():
            return

        lines = code.replace("\r\n", "\n").replace("\r", "\n").split("\n")

        print("Typing code at reduced speed...")

        previous_line = ""

        for line_index, line in enumerate(lines):
            content = self.set_line_indentation(
                line,
                line_index,
                previous_line
            )

            for character in content:
                self.type_character(character)

            if line_index < len(lines) - 1:
                pyautogui.press("enter")
                self.pause(self.min_line_delay, self.max_line_delay)

            previous_line = line

        self.pause(0.5, 1.0)
        pyautogui.hotkey("ctrl", "s")

        print("Typing completed. File saved.")

    def prepare_file_for_stream(self, relative_path, exists, workspace=None):
        """Open one exact, pre-existing workspace file in VS Code."""
        if workspace is None:
            raise ValueError("A workspace is required to open a generated file.")

        workspace_path = Path(workspace).expanduser().resolve()
        target = (workspace_path / relative_path).resolve()
        try:
            target.relative_to(workspace_path)
        except ValueError as exc:
            raise ValueError("The editor target is outside the selected workspace.") from exc

        if not exists or not target.is_file():
            raise FileNotFoundError(
                f"The approved target file must exist before opening it: {relative_path}"
            )

        if not self.focus_vscode(workspace=workspace_path):
            raise RuntimeError("VS Code could not be focused.")

        code_cli = shutil.which("code")
        if not code_cli:
            raise RuntimeError(
                "The VS Code 'code' command is not available on PATH. "
                "No editor tab was changed; enable the VS Code command-line launcher."
            )

        try:
            subprocess.run(
                [
                    code_cli,
                    "--reuse-window",
                    "--goto",
                    f"{target}:1:1",
                ],
                check=True,
                timeout=20,
                capture_output=True,
                text=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(
                f"VS Code could not open the exact target file '{relative_path}'."
            ) from exc

        self._stream_expected_file = target.name.lower()
        self._stream_expected_workspace = workspace_path.name.lower()
        # VS Code opens files asynchronously. Its native window title may still
        # describe the previously active tab briefly after the CLI returns.
        # Wait for the exact target to appear instead of checking only once.
        self._wait_for_stream_editor_focus()

        # Clear only after the exact approved target has been opened and checked.
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        time.sleep(0.2)

    def _wait_for_stream_editor_focus(self, timeout=5.0, interval=0.2):
        """Wait briefly for VS Code's active-window title to reflect the target."""
        deadline = time.monotonic() + timeout
        last_error = None

        while True:
            try:
                self._ensure_stream_editor_focus()
                return
            except RuntimeError as exc:
                last_error = exc

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError(
                    f"{last_error} VS Code did not confirm the target file "
                    f"within {timeout:.1f} seconds."
                ) from last_error

            time.sleep(min(interval, remaining))

    def _ensure_stream_editor_focus(self):
        active_window = pygetwindow.getActiveWindow()
        if active_window is None or "visual studio code" not in active_window.title.lower():
            raise RuntimeError(
                "VS Code lost focus during live generation. "
                "The remaining code was not typed."
            )

        expected_file = getattr(self, "_stream_expected_file", None)
        expected_workspace = getattr(self, "_stream_expected_workspace", None)
        title = active_window.title.lower()
        if expected_file and expected_file not in title:
            raise RuntimeError(
                "The active VS Code tab changed during live generation. "
                "The remaining code was not typed."
            )
        if expected_workspace and expected_workspace not in title:
            raise RuntimeError(
                "The active VS Code workspace changed during live generation. "
                "The remaining code was not typed."
            )

    def _paste_stream_character(self, character):
        """Insert one literal character without triggering VS Code type handlers."""
        pyperclip.copy(character)
        pyautogui.hotkey("ctrl", "v")

        if character == " ":
            self.pause(self.min_space_delay, self.max_space_delay)
            return
        if character == "\t":
            self.pause(self.min_tab_delay, self.max_tab_delay)
            return

        self.pause(self.min_char_delay, self.max_char_delay)
        if character in ".,;:!?":
            self.pause(
                self.min_punctuation_delay,
                self.max_punctuation_delay,
            )
        elif character in "{}()[]<>\"'`":
            self.pause(
                self.min_symbol_delay,
                self.max_symbol_delay,
            )

    def _type_stream_text(self, text):
        for character in text:
            self._ensure_stream_editor_focus()
            self._paste_stream_character(character)

    def _type_stream_line(self, line, line_index, previous_line):
        self._ensure_stream_editor_focus()
        self._type_stream_text(line)
        # Paste a literal newline instead of pressing Enter. This prevents
        # VS Code from injecting language-specific auto-indentation.
        pyperclip.copy("\n")
        pyautogui.hotkey("ctrl", "v")
        self.pause(self.min_line_delay, self.max_line_delay)

    def type_code_stream(self, chunks):
        """Type source visibly, one literal character at a time, without editor rewrites."""
        pending = ""
        previous_line = ""
        line_index = 0
        received = False

        try:
            original_clipboard = pyperclip.paste()
        except Exception as exc:
            raise RuntimeError(
                "MyDev could not access the system clipboard required for "
                "literal live typing. No source was typed."
            ) from exc

        try:
            for chunk in chunks:
                self._ensure_stream_editor_focus()
                if not isinstance(chunk, str):
                    raise ValueError("A streamed code fragment must be text.")
                if not chunk:
                    continue
                received = True
                pending += chunk

                while True:
                    newline_positions = [
                        position
                        for position in (pending.find("\n"), pending.find("\r"))
                        if position >= 0
                    ]
                    if not newline_positions:
                        break

                    newline_index = min(newline_positions)
                    if pending[newline_index] == "\r" and newline_index == len(pending) - 1:
                        break

                    line = pending[:newline_index]
                    separator_length = (
                        2
                        if pending[newline_index:newline_index + 2] == "\r\n"
                        else 1
                    )
                    pending = pending[newline_index + separator_length:]

                    self._type_stream_line(line, line_index, previous_line)
                    previous_line = line
                    line_index += 1

            if not received:
                raise RuntimeError("The AI did not stream any code.")

            if pending.endswith("\r"):
                pending = pending[:-1]

            if pending:
                self._ensure_stream_editor_focus()
                self._type_stream_text(pending)

            self.pause(0.5, 1.0)
        finally:
            try:
                pyperclip.copy(original_clipboard)
            except Exception:
                # Clipboard restoration must not mask the actual typing error.
                pass

    def save_current_file(self):
        pyautogui.hotkey("ctrl", "s")
        time.sleep(0.5)

    def save_new_file(self, absolute_path):
        """Save a streamed untitled editor to its approved new workspace path."""
        pyautogui.hotkey("ctrl", "shift", "s")
        time.sleep(1.0)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.write(str(absolute_path), interval=0.02)
        pyautogui.press("enter")
        time.sleep(1.2)

    def press(self, key):
        pyautogui.press(key)

    def hotkey(self, *keys):
        pyautogui.hotkey(*keys)

    def wait(self, seconds=1.0):
        time.sleep(seconds)

    def screenshot(self):
        screenshot_path = self.screenshot_dir / "current-screen.png"
        image = pyautogui.screenshot()
        image.save(screenshot_path)
        return str(screenshot_path)
