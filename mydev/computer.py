
import random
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
            matching = [
                window for window in windows
                if workspace_name in window.title.lower()
            ]
            if matching:
                windows = matching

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
        indentation, content_position = self.calculate_indentation(line)

        if line_index > 0:
            # VS Code may insert indentation automatically after Enter. Its
            # auto-indent can persist across blank lines, so deciding whether
            # to clear it from the previous source line is unreliable.
            # Always select the current line from column zero before applying
            # the exact indentation supplied by the model.
            self.press("home")
            self.press("home")
            self.hotkey("shift", "end")
            # Remove VS Code's existing auto-indent before applying the
            # exact indentation from the streamed source line.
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
        """Open the intended file in the VS Code window for the selected workspace."""
        if not self.focus_vscode(workspace=workspace):
            raise RuntimeError("VS Code could not be focused.")

        if exists:
            pyautogui.hotkey("ctrl", "p")
            time.sleep(0.4)
            pyautogui.write(str(relative_path).replace("\\", "/"), interval=0.02)
            pyautogui.press("enter")
            time.sleep(1.2)
            self._verify_active_editor_path(relative_path, workspace)
        else:
            pyautogui.hotkey("ctrl", "n")
            time.sleep(0.8)
 
        self._ensure_stream_editor_focus()

        # The caller has already obtained explicit approval to replace/create
        # this file. The existing file on disk is not saved over until validation.
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        time.sleep(0.2)

    def _verify_active_editor_path(self, relative_path, workspace):
        """Verify the active VS Code editor file without relying on window titles."""
        try:
            previous_clipboard = pyperclip.paste()
        except Exception as exc:
            raise RuntimeError(
                "Could not access the clipboard to verify the active VS Code file."
            ) from exc

        active_path = ""
        try:
            pyautogui.hotkey("ctrl", "shift", "p")
            time.sleep(0.3)
            pyautogui.write(
                "File: Copy Path of Active File",
                interval=0.02,
            )
            pyautogui.press("enter")
            time.sleep(0.3)
            active_path = pyperclip.paste().strip().strip('"')
        finally:
            try:
                pyperclip.copy(previous_clipboard)
            except Exception:
                pass

        expected = (Path(workspace) / relative_path).resolve()
        try:
            actual = Path(active_path).resolve()
        except (OSError, RuntimeError, ValueError):
            actual = None

        if not active_path or actual != expected:
            raise RuntimeError(
                "VS Code opened a different file than requested. "
                f"Expected: {expected}. Active editor: {active_path or 'unknown'}. "
                "No source was typed."
            )

    def _ensure_stream_editor_focus(self):
        active_window = pygetwindow.getActiveWindow()
        if active_window is None or "visual studio code" not in active_window.title.lower():
            raise RuntimeError(
                "VS Code lost focus during live generation. "
                "The remaining code was not typed."
            )

        # The OS window title is not a dependable active-tab identifier.
        # Keep checking that VS Code itself remains focused, without assuming
        # its title contains the current editor filename.

    def _type_stream_line(self, line, line_index, previous_line):
        self._ensure_stream_editor_focus()
        content = self.set_line_indentation(
            line,
            line_index,
            previous_line,
        )
        for character in content:
            self.type_character(character)
        self.press("enter")
        self.pause(self.min_line_delay, self.max_line_delay)

    def type_code_stream(self, chunks):
        """Type streamed source fragments while retaining the configured delays."""
        pending = ""
        previous_line = ""
        line_index = 0
        received = False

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
            content = self.set_line_indentation(
                pending,
                line_index,
                previous_line,
            )
            for character in content:
                self.type_character(character)

        self.pause(0.5, 1.0)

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
