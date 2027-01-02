import re
from collections.abc import Iterable, Iterator


# Markdown emphasis sometimes leaks into local-model source output even when
# fenced code blocks have already been removed. Only remove delimiters that
# have clear Markdown boundaries; ordinary operators such as * and ** remain.
_BOLD_OR_ITALIC = re.compile(
    r"(?<![A-Za-z0-9_*])(\\*{1,2})(?=\\S)(.+?)(?<=\\S)\\1(?![A-Za-z0-9_*])"
)
_SPACED_UNDERSCORE_EMPHASIS = re.compile(
    r"(?<![A-Za-z0-9_])_([A-Za-z][A-Za-z0-9]*)[ \\t]+_(?![A-Za-z0-9_])"
)
_BOLD_BEFORE_BLOCK = re.compile(r"(?<=\\w)\\*\\*(?=\\{)")
_BOLD_AFTER_TOKEN = re.compile(r"(?<=\\w)\\*\\*(?=[.,;:!?)}\\]])")
_TRAILING_BOLD_BEFORE_CLOSER = re.compile(r"(?<![A-Za-z0-9_])\\*\\*(?=[)}\\]])")


def _clean_code_segment(segment: str) -> str:
    previous = None
    while previous != segment:
        previous = segment
        segment = _BOLD_OR_ITALIC.sub(r"\\2", segment)
        segment = _SPACED_UNDERSCORE_EMPHASIS.sub(r"\\1", segment)
        segment = _BOLD_BEFORE_BLOCK.sub("", segment)
        segment = _BOLD_AFTER_TOKEN.sub("", segment)
        segment = _TRAILING_BOLD_BEFORE_CLOSER.sub("", segment)
    return segment


def _clean_line(line: str) -> str:
    # Keep quoted strings (including Markdown-looking text) byte-for-byte.
    output = []
    segment = []
    quote = None
    escaped = False
    for character in line:
        if quote is not None:
            output.append(character)
            if escaped:
                escaped = False
            elif character == "\\\\":
                escaped = True
            elif character == quote:
                quote = None
            continue

        if character in {"\\'", '"', "`"}:
            output.append(_clean_code_segment("".join(segment)))
            segment.clear()
            quote = character
            output.append(character)
        else:
            segment.append(character)

    output.append(_clean_code_segment("".join(segment)))
    return "".join(output)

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
