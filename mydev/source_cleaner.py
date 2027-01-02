import re
from collections.abc import Iterable, Iterator


# Markdown emphasis sometimes leaks into local-model source output even when
# fenced code blocks have already been removed. Only remove delimiters that
# have clear Markdown boundaries; ordinary operators such as * and ** remain.
_BOLD_OR_ITALIC = re.compile(
    r"(?<![A-Za-z0-9_*])(\*{1,2})(?=\S)(.+?)(?<=\S)\1(?![A-Za-z0-9_*])"
)
_TRAILING_BOLD_BEFORE_CLOSER = re.compile(r"(?<![A-Za-z0-9_])\*\*(?=[)}\]])")
_SPACED_UNDERSCORE_EMPHASIS = re.compile(
    r"(?<![A-Za-z0-9_])_([A-Za-z][A-Za-z0-9]*)[ \t]+_(?![A-Za-z0-9_])"
)


def _clean_line(line: str) -> str:
    previous = None
    while previous != line:
        previous = line
        line = _BOLD_OR_ITALIC.sub(r"\2", line)
        line = _SPACED_UNDERSCORE_EMPHASIS.sub(r"\1", line)
        line = _TRAILING_BOLD_BEFORE_CLOSER.sub("", line)
    return line


def strip_markdown_emphasis(fragments: Iterable[str]) -> Iterator[str]:
    """Remove leaked inline Markdown emphasis while streaming complete lines.

    Buffering is limited to one source line, so code still appears in the
    editor as the model generates it. No typing-delay settings are changed.
    """
    pending = ""
    for fragment in fragments:
        if not isinstance(fragment, str):
            raise TypeError("Stream fragments must be strings.")
        if not fragment:
            continue
        pending += fragment
        while True:
            newline = pending.find("\n")
            if newline < 0:
                break
            line = pending[:newline]
            separator = "\n"
            if line.endswith("\r"):
                line = line[:-1]
                separator = "\r\n"
            pending = pending[newline + 1:]
            yield _clean_line(line) + separator

    if pending:
        yield _clean_line(pending)
