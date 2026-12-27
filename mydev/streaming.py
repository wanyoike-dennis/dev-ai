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
    """Unwrap a model response that serialized an entire source file as one string.

    The decision is made from the first encoded source line, so normal source
    generation remains incremental. JSON escaping is decoded only after that
    line looks like actual source code; ordinary Python string literals pass
    through untouched.
    """
    buffered = ""
    quote = None
    decided = False
    wrapped = False

    for fragment in fragments:
        if not isinstance(fragment, str):
            raise TypeError("Stream fragments must be strings.")
        if not fragment:
            continue

        if decided and not wrapped:
            yield fragment
            continue

        if not decided:
            for position, character in enumerate(fragment):
                if quote is None:
                    if character.isspace() and not buffered:
                        buffered += character
                        continue
                    if character in {"'", '"'} and not buffered:
                        quote = character
                        buffered += character
                        continue
                    buffered += fragment[position:]
                    decided = True
                    break

                buffered += character
                if character != "n":
                    continue

                slash_end = len(buffered) - 1
                slash_start = slash_end
                while slash_start > 0 and buffered[slash_start - 1] == "\\":
                    slash_start -= 1
                slash_count = slash_end - slash_start
                if slash_count == 0 or slash_count % 2 == 0:
                    continue

                first_line = buffered[1:slash_start]
                first_line += "\\" * (slash_count // 2)
                if _SOURCE_FIRST_LINE.match(first_line):
                    yield first_line + "\n"
                    buffered = ""
                    decided = True
                    wrapped = True
                    break

                yield buffered
                buffered = ""
                decided = True
                break

            if not decided:
                continue

            if not wrapped:
                if buffered:
                    yield buffered
                continue

            remainder = fragment[position + 1:]
            fragment = remainder

        if not wrapped:
            continue

        output = []
        slash_count = 0
        closed = False
        for character in fragment:
            if closed:
                if not character.isspace():
                    output.append(character)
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

        if slash_count:
            output.extend("\\" * slash_count)
        if output:
            yield "".join(output)

    if not decided:
        if buffered:
            yield buffered
    elif not wrapped and buffered:
        yield buffered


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
