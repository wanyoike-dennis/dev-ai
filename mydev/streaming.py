import re
from collections.abc import Iterable, Iterator


_OPENING_FENCE = re.compile(r"[ \t]*\x60{3}[^\r\n]*[ \t]*")
_CLOSING_FENCE = re.compile(r"(?:^|\r?\n)[ \t]*\x60{3}[ \t]*(?:\r?\n)?$")


def strip_markdown_fences(fragments: Iterable[str]) -> Iterator[str]:
    """Remove optional outer Markdown fences without buffering the whole stream."""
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
            newline = re.search(r"\r?\n", opening_buffer)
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
        if tail[end:end + 1] in {"\n", "\r"}:
            end += 1
        if end:
            yield tail[:end]
    elif tail:
        yield tail



_SOURCE_FIRST_LINE = re.compile(
    r"^\s*(?:#|from\s|import\s|(?:async\s+)?def\s|class\s|@|"
    r"if\s|for\s|while\s|try\s*:|with\s|return\s|raise\s|"
    r"print\s*\(|[A-Za-z_]\w*\s*=|'''|\"\"\")"
)


def unwrap_serialized_source(fragments: Iterable[str]) -> Iterator[str]:
    """Unwrap a model response that serialized a whole source file as one string."""
    buffered = ""
    mode = "undecided"
    quote = None
    slash_count = 0
    closed = False

    for fragment in fragments:
        if not isinstance(fragment, str):
            raise TypeError("Stream fragments must be strings.")
        if not fragment:
            continue

        if mode == "undecided":
            buffered += fragment
            if not buffered:
                continue
            if buffered[0] not in {"'", '"'}:
                mode = "plain"
                yield buffered
                buffered = ""
                continue

            # A real line break means this is ordinary Python source beginning
            # with a string literal/docstring, not a serialized outer wrapper.
            if "\n" in buffered or "\r" in buffered:
                mode = "plain"
                yield buffered
                buffered = ""
                continue

            separator_index = None
            separator_start = None
            separator_slashes = 0
            for index, character in enumerate(buffered):
                if character != "n":
                    continue
                slash_start = index
                while slash_start > 0 and buffered[slash_start - 1] == "\\":
                    slash_start -= 1
                count = index - slash_start
                if count % 2 == 1:
                    separator_index = index
                    separator_start = slash_start
                    separator_slashes = count
                    break

            if separator_index is None:
                continue

            first_line = buffered[1:separator_start]
            first_line += "\\" * (separator_slashes // 2)
            if not _SOURCE_FIRST_LINE.match(first_line):
                mode = "plain"
                yield buffered
                buffered = ""
                continue

            quote = buffered[0]
            mode = "wrapped"
            yield first_line + "\n"
            buffered = buffered[separator_index + 1:]
            if not buffered:
                continue
            fragment = buffered
            buffered = ""

        if mode == "plain":
            if fragment and fragment != buffered:
                yield fragment
            continue

        output = []
        for character in fragment:
            if closed:
                if not character.isspace():
                    raise ValueError(
                        "Unexpected content after serialized source wrapper."
                    )
                continue

            if character == "\\":
                slash_count += 1
                continue

            if slash_count:
                output.extend("\\" * (slash_count // 2))
                if slash_count % 2:
                    escapes = {
                        "n": "\n",
                        "r": "\r",
                        "t": "\t",
                        "b": "\b",
                        "f": "\f",
                        "/": "/",
                        quote: quote,
                        "\\": "\\",
                    }
                    output.append(escapes.get(character, "\\" + character))
                elif character == quote:
                    closed = True
                else:
                    output.append(character)
                slash_count = 0
                continue

            if character == quote:
                closed = True
            else:
                output.append(character)

        if output:
            yield "".join(output)

    if mode == "undecided":
        if buffered:
            yield buffered
    elif mode == "wrapped" and not closed:
        if slash_count:
            raise ValueError("Serialized source wrapper ended with an incomplete escape.")
        raise ValueError("Serialized source wrapper was not closed.")


def normalize_escaped_newlines(fragments: Iterable[str]) -> Iterator[str]:
    """Convert escaped line separators outside Python strings into real newlines.

    Some local models emit the two-character sequence \\n between source
    lines instead of an actual newline. Convert those separators incrementally
    while preserving escapes inside single, double, and triple-quoted strings.
    """
    buffer = ""
    in_string = False
    quote = ""
    triple_quoted = False
    escaped = False
    in_comment = False

    for fragment in fragments:
        if not isinstance(fragment, str):
            raise TypeError("Stream fragments must be strings.")
        if not fragment:
            continue

        buffer += fragment
        output = []
        position = 0

        while position < len(buffer):
            character = buffer[position]

            if in_string:
                if escaped:
                    output.append(character)
                    escaped = False
                    position += 1
                    continue

                if character == "\\":
                    if position + 1 >= len(buffer):
                        break
                    output.append(character)
                    escaped = True
                    position += 1
                    continue

                if character == quote:
                    if triple_quoted:
                        remaining = buffer[position:]
                        if len(remaining) < 3 and remaining == quote * len(remaining):
                            break
                        if buffer.startswith(quote * 3, position):
                            output.append(quote * 3)
                            position += 3
                            in_string = False
                            triple_quoted = False
                            quote = ""
                            continue
                    else:
                        output.append(character)
                        position += 1
                        in_string = False
                        quote = ""
                        continue

                output.append(character)
                position += 1
                continue

            if in_comment:
                if character == "\\":
                    slash_end = position
                    while slash_end < len(buffer) and buffer[slash_end] == "\\":
                        slash_end += 1
                    if slash_end == len(buffer):
                        break
                    if buffer[slash_end] == "n":
                        output.append("\n")
                        position = slash_end + 1
                        in_comment = False
                        continue
                    output.extend(buffer[position:slash_end])
                    position = slash_end
                    continue
                output.append(character)
                position += 1
                if character in "\r\n":
                    in_comment = False
                continue

            if character == "#":
                output.append(character)
                in_comment = True
                position += 1
                continue

            if character == "\\":
                slash_end = position
                while slash_end < len(buffer) and buffer[slash_end] == "\\":
                    slash_end += 1
                if slash_end == len(buffer):
                    break
                if buffer[slash_end] == "n":
                    output.append("\n")
                    position = slash_end + 1
                else:
                    output.extend(buffer[position:slash_end])
                    position = slash_end
                continue

            if character in {"'", '"'}:
                remaining = buffer[position:]
                if len(remaining) < 3 and remaining == character * len(remaining):
                    break
                if buffer.startswith(character * 3, position):
                    output.append(character * 3)
                    position += 3
                    in_string = True
                    quote = character
                    triple_quoted = True
                    escaped = False
                else:
                    output.append(character)
                    position += 1
                    in_string = True
                    quote = character
                    triple_quoted = False
                    escaped = False
                continue

            output.append(character)
            position += 1

        buffer = buffer[position:]
        if output:
            yield "".join(output)

    if buffer:
        yield buffer

def prepare_source_stream(fragments: Iterable[str], path: str) -> Iterator[str]:
    """Apply only source-safe stream handling, with legacy decoding limited to Python.

    Other languages are passed through unchanged apart from optional outer
    Markdown-fence removal. This prevents Python escape/comment heuristics from
    rewriting JavaScript, Kotlin, HTML, CSS, SQL, and other source languages.
    """
    suffix = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    if suffix == "py":
        fragments = normalize_escaped_newlines(fragments)
        fragments = unwrap_serialized_source(fragments)
    yield from strip_markdown_fences(fragments)

