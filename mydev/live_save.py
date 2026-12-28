def save_streamed_editor_file(computer, file_manager, relative_path, content):
    """Save through VS Code and verify disk contents without a competing writer."""
    computer.save_current_file()
    saved_content = file_manager.read_file(relative_path)
    if saved_content != content:
        raise RuntimeError(
            "VS Code did not save the exact generated source. "
            "The on-disk file was not overwritten by MyDev; "
            "review the editor's save/conflict notification."
        )
    return relative_path
