import time


SAVE_VERIFY_ATTEMPTS = 8
SAVE_VERIFY_INTERVAL_SECONDS = 0.25


def _describe_mismatch(expected, actual):
    expected_lines = expected.splitlines()
    actual_lines = actual.splitlines()
    for index, (expected_line, actual_line) in enumerate(
        zip(expected_lines, actual_lines), start=1
    ):
        if expected_line != actual_line:
            return (
                f"First difference is on line {index}. "
                f"Generated: {expected_line[:120]!r}; "
                f"saved: {actual_line[:120]!r}."
            )

    if len(expected_lines) != len(actual_lines):
        return (
            f"Line counts differ (generated: {len(expected_lines)}, "
            f"saved: {len(actual_lines)})."
        )

    return "The saved file differs in line endings or trailing whitespace."


def save_streamed_editor_file(computer, file_manager, relative_path, content):
    """Save through VS Code and allow its save/format hooks to finish."""
    computer.save_current_file()

    saved_content = ""
    for attempt in range(SAVE_VERIFY_ATTEMPTS):
        saved_content = file_manager.read_file(relative_path)
        if saved_content == content:
            return relative_path
        if attempt < SAVE_VERIFY_ATTEMPTS - 1:
            time.sleep(SAVE_VERIFY_INTERVAL_SECONDS)

    raise RuntimeError(
        "VS Code did not save the exact generated source after "
        f"{SAVE_VERIFY_ATTEMPTS} checks "
        f"({len(content)} generated characters; "
        f"{len(saved_content)} saved characters). "
        f"{_describe_mismatch(content, saved_content)} "
        "MyDev did not overwrite the on-disk file. "
        "Check the VS Code tab, formatter, and save/conflict notification."
    )
