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
    """Save the active VS Code editor and verify its exact on-disk contents.

    This is the shared save path for both develop and write-live. It deliberately
    has no filesystem-write fallback: a mismatch is reported for the user to
    resolve in the editor.
    """
    if not isinstance(content, str):
        raise ValueError("Source content must be text.")
    if not relative_path or not str(relative_path).strip():
        raise ValueError("A target file path is required.")

    computer.save_current_file()

    saved_content = ""
    last_read_error = None
    for attempt in range(SAVE_VERIFY_ATTEMPTS):
        try:
            saved_content = file_manager.read_file(relative_path)
            last_read_error = None
            if saved_content == content:
                return relative_path
        except (FileNotFoundError, OSError) as exc:
            last_read_error = exc

        if attempt < SAVE_VERIFY_ATTEMPTS - 1:
            time.sleep(SAVE_VERIFY_INTERVAL_SECONDS)

    if last_read_error is not None:
        detail = f"Could not read the saved file: {last_read_error}"
    else:
        detail = _describe_mismatch(content, saved_content)

    raise RuntimeError(
        "VS Code did not save the exact generated source after "
        f"{SAVE_VERIFY_ATTEMPTS} checks "
        f"({len(content)} generated characters; "
        f"{len(saved_content)} saved characters). "
        f"{detail} "
        "MyDev did not overwrite the on-disk file. "
        "Check the VS Code tab, formatter, and save/conflict notification."
    )
