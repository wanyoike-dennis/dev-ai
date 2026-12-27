
import random
import time
from pathlib import Path

import pyautogui
import pygetwindow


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

    def focus_vscode(self):
        windows = pygetwindow.getAllWindows()

        for window in windows:
            if "visual studio code" in window.title.lower():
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
            previous_indent, previous_position = (
                self.calculate_indentation(previous_line)
            )

            previous_content = previous_line[previous_position:]

            has_auto_indent = (
                previous_indent > 0
                or indentation > 0
                or previous_content.rstrip().endswith(":")
            )

            if has_auto_indent:
                pyautogui.press("home")
                pyautogui.hotkey("shift", "home")
                pyautogui.press("backspace")

        full_tabs = indentation // self.tab_size
        remaining_spaces = indentation % self.tab_size

        for _ in range(full_tabs):
            pyautogui.press("tab")
            self.pause(self.min_tab_delay, self.max_tab_delay)

        for _ in range(remaining_spaces):
            pyautogui.press("space")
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
