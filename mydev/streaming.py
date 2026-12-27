import re
from collections.abc import Iterable, Iterator


_OPENING_FENCE = re.compile(r"[ \\t]*```[^\\r\\n]*[ \\t]*")
_CLOSING_FENCE = re.compile(r"(?:^|\\r?\\n)[ \\t]*```[ \\t]*(?:\\r?\\n)?$")


def strip_markdown_fences(fragments: Iterable[str]) -> Iterator[str]:
    """Remove optional outer Markdown fences without buffering the whole stream.

    The opening line is held until it can be identified. A short tail is held
    back so a closing fence split across Ollama packets is never typed into
    the editor. All other source fragments are yielded incrementally.
    """
    opening_buffer = ""
    opening_checked = False
    tail = ""

    for fragment in fragments:
        if not isinstance(fragment, str):
            raise TypeError("Stream fragments must be strings.")
        if not fragment:
            continue

        if not opening_checked:
            opening_buffer += fragment
            newline = re.search(r"\\r?\\n", opening_buffer)
            if newline is None:
                continue

            first_line = opening_buffer[:newline.start()]
            remainder = opening_buffer[newline.end():]
            opening_checked = True

            if _OPENING_FENCE.fullmatch(first_line):
                tail = remainder
            else:
                tail = opening_buffer
                opening_buffer = ""
        else:
            tail += fragment

        if len(tail) > 8:
            safe_length = len(tail) - 8
            yield tail[:safe_length]
            tail = tail[safe_length:]

    if not opening_checked:
        if not _OPENING_FENCE.fullmatch(opening_buffer.strip()):
            tail = opening_buffer

    closing = _CLOSING_FENCE.search(tail)
    if closing:
        end = closing.start()
        if tail[end:end + 1] in {"\\n", "\\r"}:
            end += 1
        if end:
            yield tail[:end]
    elif tail:
        yield tail
