
import ast
import json
import os
import re
import socket
import urllib.error
import urllib.request
from pathlib import PurePosixPath, PureWindowsPath

from dotenv import load_dotenv


load_dotenv()


MAX_REGENERATION_ATTEMPTS = 2


SYSTEM_INSTRUCTIONS = """
You are MyDev AI, a local software development agent.

You help users build, maintain, debug and improve real software projects.

SUPPORTED TECHNOLOGIES:
Python, JavaScript, TypeScript, React, JSX, TSX, HTML, CSS,
Kotlin, Java, Android Jetpack Compose, SQL, Node.js, NestJS
and React Native.

DEVELOPMENT RULES:
- Inspect supplied project context before proposing changes.
- Preserve existing architecture and working functionality.
- Prefer minimal, focused changes.
- Return complete file contents, never partial patches.
- Follow existing coding conventions.
- Never invent project details.
- Never expose passwords, API keys or secrets.
- Never modify environment files, credentials or secret files.
- Never propose deleting files.
- Do not execute commands yourself.
- Do not wrap file contents in Markdown code fences.
- Do not include explanatory text inside generated source files.
- Never claim changes have already been applied or tested.
"""


CHANGE_FORMAT_INSTRUCTIONS = """
Return ONLY a valid JSON object with this structure:

{
  "summary": "Brief explanation of the implementation.",
  "changes": [
    {
      "path": "relative/path/to/file.py",
      "action": "create",
      "content": "Complete file contents."
    }
  ]
}

RULES:
1. Root object must contain summary and changes.
2. changes must be a JSON array.
3. Each change must contain path, action and content.
4. action must be create or replace.
5. Paths must be relative to the selected workspace.
6. Never use absolute paths or parent-directory traversal.
7. Never propose deleting files.
8. Never modify environment files, credentials, keys or secrets.
9. Never include Markdown fences around JSON.
10. Return complete file contents, not patches.
11. Change as few files as possible.
12. Propose no more than three files.
13. If context is insufficient, return an empty changes array.
14. Do not claim changes have been applied or tested.
15. Empty Python __init__.py package marker files are allowed.
16. Never return empty content for ordinary source or test files.
"""


class AIEngine:

    def __init__(self):

        self.model = os.getenv(
            "OLLAMA_MODEL",
            "qwen2.5-coder:3b"
        )

        self.host = os.getenv(
            "OLLAMA_HOST",
            "http://localhost:11434"
        ).rstrip("/")

        self.timeout = int(
            os.getenv("OLLAMA_TIMEOUT", "600")
        )

        self.history = []

    def _request(self, payload):

        request = urllib.request.Request(
            url=f"{self.host}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:

            with urllib.request.urlopen(
                request,
                timeout=self.timeout
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            message = result.get("message", {})

            if not isinstance(message, dict):
                raise RuntimeError(
                    "Ollama returned an invalid message."
                )

            content = message.get("content", "")

            if not isinstance(content, str):
                raise RuntimeError(
                    "Ollama returned invalid response content."
                )

            return content.strip()

        except urllib.error.HTTPError as exc:

            error_body = exc.read().decode(
                "utf-8",
                errors="replace"
            )

            raise RuntimeError(
                f"Ollama HTTP {exc.code}: {error_body}"
            ) from exc

        except urllib.error.URLError as exc:

            raise RuntimeError(
                "Cannot connect to Ollama. "
                "Make sure Ollama is running."
            ) from exc

        except (socket.timeout, TimeoutError) as exc:

            raise RuntimeError(
                "The local AI request timed out. "
                "Try a shorter request."
            ) from exc

        except json.JSONDecodeError as exc:

            raise RuntimeError(
                "Ollama returned an invalid response."
            ) from exc

    @staticmethod
    def _clean_generated_content(content, path=None):

        if not isinstance(content, str):
            raise ValueError(
                "Generated file content must be text."
            )

        content = content.strip()

        # An empty __init__.py is a valid Python package marker.
        if not content:

            if (
                path
                and PurePosixPath(
                    path.replace("\\", "/")
                ).name == "__init__.py"
            ):
                return ""

            # Keep empty content temporarily.
            # The validation stage will request regeneration.
            return ""

        match = re.fullmatch(
            r"```[a-zA-Z0-9_+#.-]*[ \t]*\r?\n"
            r"(.*?)"
            r"\r?\n```",
            content,
            flags=re.DOTALL
        )

        if match:
            content = match.group(1)

        return content.rstrip() + "\n"

    @staticmethod
    def _validate_stream_prefix(path, content):
        """Reject unmistakable cross-language output before it reaches the editor."""
        suffix = PurePosixPath(path).suffix.lower()
        if suffix not in {".tsx", ".ts", ".jsx", ".js"}:
            return
        lines = content.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        first_source_line = next(
            (line.strip() for line in lines if line.strip()),
            "",
        )
        if first_source_line.startswith("{") or re.match(
            r'^(?:"(?:summary|changes|path|action|content)\s*:|'
            r"'(?:summary|changes|path|action|content)'\s*:)",
            first_source_line,
        ):
            raise ValueError(
                f"Generated {suffix} file '{path}' is a JSON plan or serialized "
                "response, not source code. Generation stopped before typing."
            )

        python_start = (
            first_source_line.startswith(("from ", "def ", "async def "))
            or re.match(r"^(?:print\\s*\\(|(?:if|elif|else|for|while|try|except|finally|with)\\b)", first_source_line)
        )
        if python_start:
            raise ValueError(
                f"Generated {suffix} file '{path}' begins with Python syntax. "
                "Generation stopped before the invalid line was typed."
            )

        valid_starts = (
            "import ", "export ", "const ", "let ", "var ",
            "function ", "async function ", "class ", "interface ",
            "type ", "enum ", "namespace ", "declare ",
            "//", "/*", "/**", "'use strict'", '"use strict"',
            "'use client'", '"use client"',
        )
        if first_source_line and not first_source_line.startswith(valid_starts):
            raise ValueError(
                f"Generated {suffix} file '{path}' does not begin with a "
                "recognisable TypeScript/JavaScript source declaration. "
                "Generation stopped before typing."
            )

        for line_number, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith(("from ", "def ", "async def ")):
                raise ValueError(
                    f"Generated {suffix} file '{path}' begins with Python syntax. "
                    "Generation stopped before the invalid line was typed."
                )
            python_only = (
                re.match(r"^(?:from\s+[A-Za-z_]\w*(?:\\.[A-Za-z_]\w*)*\s+import\s+)", stripped)
                or re.match(r"^(?:async\s+)?def\s+[A-Za-z_]\w*\s*\(", stripped)
                or re.match(r"^(?:if|elif|else|for|while|try|except|finally|with)\\b.*:\s*$", stripped)
                or re.match(r"^print\s*\(", stripped)
            )
            if python_only:
                raise ValueError(
                    f"Generated {suffix} file '{path}' contains Python syntax "
                    f"on line {line_number}. Generation stopped before that "
                    "content was typed. Retry with a language-specific request."
                )

    @staticmethod
    def _validate_generated_content(path, content):

        AIEngine._validate_stream_prefix(path, content)

        suffix = PurePosixPath(path).suffix.lower()

        if suffix == ".py":
            try:
                parsed_json = json.loads(content)
            except json.JSONDecodeError:
                parsed_json = None

            if (
                isinstance(parsed_json, dict)
                and isinstance(parsed_json.get("summary"), str)
                and ("files" in parsed_json or "changes" in parsed_json)
            ):
                raise ValueError(
                    f"The AI returned a development plan instead of "
                    f"Python source for '{path}'. The file was not saved. "
                    "Retry generation after clearing stale plan content."
                )

            # Keep Python indentation deterministic before any source is
            # streamed into the editor or persisted to disk. AST parsing alone
            # accepts tabs and several non-standard indentation widths.
            for line_number, line in enumerate(content.splitlines(), start=1):
                leading = line[:len(line) - len(line.lstrip(" \t"))]
                if "\t" in leading:
                    raise ValueError(
                        f"Generated Python file '{path}' uses a tab for indentation "
                        f"on line {line_number}. Use four spaces per indentation level."
                    )
                if len(leading) % 4:
                    raise ValueError(
                        f"Generated Python file '{path}' has inconsistent indentation "
                        f"on line {line_number}. Use four spaces per indentation level."
                    )

            try:
                tree = ast.parse(content, filename=path)
            except SyntaxError as exc:
                location = (
                    f"line {exc.lineno}"
                    if exc.lineno
                    else "unknown line"
                )
                raise ValueError(
                    f"Generated Python file '{path}' "
                    f"contains a syntax error at {location}: "
                    f"{exc.msg}"
                ) from exc

            # A complete source file accidentally returned as one quoted
            # string is valid Python syntax, but would type every escaped
            # line separator literally into a single editor line.
            if (
                len(tree.body) == 1
                and isinstance(tree.body[0], ast.Expr)
                and isinstance(tree.body[0].value, ast.Constant)
                and isinstance(tree.body[0].value.value, str)
            ):
                serialized = tree.body[0].value.value
                if (
                    "\n" in serialized
                    and re.match(
                        r"^\s*(?:#|from\s|import\s|"
                        r"(?:async\s+)?def\s|class\s|@|"
                        r"if\s|for\s|while\s|print\s*\(|"
                        r"[A-Za-z_]\w*\s*=)",
                        serialized,
                    )
                ):
                    raise ValueError(
                        f"Generated Python file '{path}' contains the entire "
                        "source serialized as a string literal. The stream "
                        "must contain source code, not a quoted representation."
                    )

            # Reject dynamic code execution in newly generated Python.
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in {"eval", "exec"}
                ):
                    raise ValueError(
                        f"Generated Python file '{path}' uses "
                        f"unsafe dynamic execution via {node.func.id}(). "
                        "Use explicit, safe operations instead."
                    )

            # Control-flow statements that leave a finally block can
            # suppress active exceptions and produce SyntaxWarnings.
            def inspect_finally(statements):
                for statement in statements:
                    if isinstance(statement, (ast.Break, ast.Continue, ast.Return)):
                        kind = type(statement).__name__.lower()
                        raise ValueError(
                            f"Generated Python file '{path}' contains "
                            f"'{kind}' inside a finally block. "
                            "Move control flow outside finally."
                        )
                    if isinstance(
                        statement,
                        (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda),
                    ):
                        continue
                    for field_name, value in ast.iter_fields(statement):
                        if field_name == "finalbody":
                            continue
                        if isinstance(value, list):
                            inspect_finally([
                                child for child in value if isinstance(child, ast.stmt)
                            ])
                        elif isinstance(value, ast.stmt):
                            inspect_finally([value])

            for node in ast.walk(tree):
                if isinstance(node, ast.Try):
                    inspect_finally(node.finalbody)

    @staticmethod
    def _exclude_target_file_context(project_context, target_path):
        """Remove the target's existing contents from its own generation context."""
        target_key = target_path.replace("\\", "/").casefold()
        sections = re.split(r"(?=\n\nFILE: )", project_context)
        filtered = []

        for section in sections:
            match = re.match(r"\n\nFILE: ([^\n]+)", section)
            if match:
                context_path = match.group(1).replace("\\", "/").casefold()
                if context_path == target_key:
                    continue
            filtered.append(section)

        return "".join(filtered)

    @staticmethod
    def _validate_path(path):

        if not isinstance(path, str) or not path.strip():
            raise ValueError(
                "A proposed file has no valid path."
            )

        normalized = path.replace("\\", "/")

        posix_path = PurePosixPath(normalized)
        windows_path = PureWindowsPath(path)

        if (
            posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or ".." in posix_path.parts
            or ".." in windows_path.parts
        ):

            raise ValueError(
                f"Unsafe file path proposed by AI: {path}"
            )

        if normalized.startswith("/"):
            raise ValueError(
                "Absolute paths are not allowed."
            )

        if any(
            part.lower() in {
                ".env",
                ".mydev_backups",
                ".git",
                ".venv",
                "venv",
                "node_modules"
            }
            for part in posix_path.parts
        ):

            raise ValueError(
                f"Protected path proposed by AI: {path}"
            )

        filename = posix_path.name.lower()

        if filename.startswith(".env"):

            raise ValueError(
                "Environment files cannot be modified."
            )

        return normalized

    def _parse_proposal(self, answer):

        try:

            proposal = json.loads(answer)

        except json.JSONDecodeError as exc:

            raise RuntimeError(
                "The AI did not return valid change instructions."
            ) from exc

        if not isinstance(proposal, dict):
            raise RuntimeError(
                "Invalid development proposal."
            )

        summary = proposal.get("summary")
        changes = proposal.get("changes")

        if not isinstance(summary, str):
            raise RuntimeError(
                "The proposal has no valid summary."
            )

        if not isinstance(changes, list):
            raise RuntimeError(
                "The proposal has no valid changes list."
            )

        if len(changes) > 3:

            raise RuntimeError(
                "The AI proposed too many files. "
                "Split the task into smaller requests."
            )

        validated_changes = []
        seen_paths = set()

        for change in changes:

            if not isinstance(change, dict):
                raise RuntimeError(
                    "Invalid file change entry."
                )

            path = self._validate_path(
                change.get("path")
            )

            action = change.get("action")
            content = change.get("content")

            if action not in {"create", "replace"}:

                raise RuntimeError(
                    f"Unsupported action for {path}."
                )

            if not isinstance(content, str):

                raise RuntimeError(
                    f"Missing complete file content for {path}."
                )

            path_key = path.lower()

            if path_key in seen_paths:

                raise RuntimeError(
                    "The AI proposed the same file more than once: "
                    f"{path}"
                )

            seen_paths.add(path_key)

            content = self._clean_generated_content(
                content,
                path
            )

            validated_changes.append({
                "path": path,
                "action": action,
                "content": content
            })

        return {
            "summary": summary,
            "changes": validated_changes
        }

    def _find_invalid_python(self, changes):

        for index, change in enumerate(changes):

            path = change["path"]
            content = change["content"]

            filename = PurePosixPath(
                path.replace("\\", "/")
            ).name

            # Empty __init__.py files are valid.
            if not content.strip() and filename != "__init__.py":

                return (
                    index,
                    f"Generated file '{path}' is empty. "
                    "Complete file content is required."
                )

            try:

                self._validate_generated_content(
                    path,
                    content
                )

            except ValueError as exc:

                return index, str(exc)

        return None

    def _regenerate_invalid_file(
        self,
        change,
        error_message,
        attempt
    ):

        print(
            f"\nMyDev AI detected an invalid or empty file: "
            f"{change['path']}."
        )

        print(
            f"Regenerating file "
            f"({attempt}/{MAX_REGENERATION_ATTEMPTS})..."
        )

        repair_instructions = f"""
A previously generated file failed validation.

FILE PATH:
{change['path']}

REQUIRED ACTION:
{change['action']}

VALIDATION ERROR:
{error_message}

PREVIOUS GENERATED CONTENT:
{change['content']}

TASK:
Regenerate this entire file from scratch.

IMPORTANT REQUIREMENTS:
- Return complete file contents.
- Fix the reported validation error.
- Never return empty content for an ordinary source or test file.
- Use actual newline characters between source code lines.
- Do not write literal backslash-n sequences as line separators.
- Do not escape ordinary source code unnecessarily.
- Do not return JSON strings as source code.
- Do not use Markdown code fences.
- Do not include explanatory text inside the file.
- Preserve the original requested functionality.
- Keep imports relevant to the file.
- Do not introduce unrelated code.
- Use readable, conventional multi-line formatting.
- Indentation is mandatory: use spaces only, never tabs.
- In Python files, use exactly four spaces for each block indentation level.
- In every language, indentation must follow actual syntax/block nesting, not the previous line's leading whitespace.
- Never progressively add indentation to successive statements unless each statement opens a genuinely deeper nested block.
- Align sibling statements at exactly the same indentation column and return to the parent level when a block ends.
- Do not use staircase, drifting, or cumulative indentation.
- Never use eval() or exec(); use explicit, safe operations.
- Do not put return, break, or continue statements inside finally blocks.
- Avoid broad exception handling and ensure interactive loops have a clean exit path.
- An empty __init__.py is allowed when appropriate.

Return exactly one file using the required JSON structure.
Use the exact same path and action as the original file.
"""

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        SYSTEM_INSTRUCTIONS
                        + "\n\n"
                        + CHANGE_FORMAT_INSTRUCTIONS
                    )
                },
                {
                    "role": "user",
                    "content": repair_instructions
                }
            ],
            "format": "json",
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "num_ctx": 4096,
                "num_predict": 1800,
                "temperature": 0.1
            }
        }

        answer = self._request(payload)

        repair_proposal = self._parse_proposal(answer)

        if len(repair_proposal["changes"]) != 1:

            raise RuntimeError(
                "The regeneration response must contain exactly one file."
            )

        regenerated = repair_proposal["changes"][0]

        if regenerated["path"] != change["path"]:

            raise RuntimeError(
                "The AI changed the original file path "
                "during regeneration."
            )

        if regenerated["action"] != change["action"]:

            raise RuntimeError(
                "The AI changed the original file action "
                "during regeneration."
            )

        return regenerated

    def ask(self, prompt, project_context=None):

        if not prompt or not prompt.strip():
            return (
                "Please enter a question or coding instruction."
            )

        user_message = prompt.strip()

        if project_context:

            user_message = (
                "PROJECT CONTEXT:\n"
                f"{project_context[:24000]}\n\n"
                "USER REQUEST:\n"
                f"{user_message}"
            )

        messages = [
            {
                "role": "system",
                "content": SYSTEM_INSTRUCTIONS
            }
        ]

        messages.extend(self.history[-4:])

        messages.append({
            "role": "user",
            "content": user_message
        })

        answer = self._request({
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "num_ctx": 4096,
                "num_predict": 1200,
                "temperature": 0.2
            }
        })

        if not answer:
            return (
                "The local AI returned an empty response."
            )

        self.history.extend([
            {
                "role": "user",
                "content": user_message
            },
            {
                "role": "assistant",
                "content": answer
            }
        ])

        self.history = self.history[-8:]

        return answer

    def plan_changes(self, prompt, project_context):
        """Ask for file targets and an implementation summary without generating code."""
        if not prompt or not prompt.strip():
            raise ValueError("Enter a development request.")
        if not project_context:
            raise ValueError("Project context is required for development requests.")

        plan_instructions = """
Return ONLY valid JSON with this structure:
{
  "summary": "Short implementation plan.",
  "files": [
    {
      "path": "relative/path/to/file.py",
      "action": "create",
      "reason": "Why this file needs to change."
    }
  ]
}
Rules:
- Return no more than three files.
- Use only create or replace actions.
- Use workspace-relative paths only.
- Never use absolute paths, parent traversal, secrets, or environment files.
- Do not include source code in this plan.
- Prefer the smallest focused set of files.
- If no safe change is possible, return an empty files array.
"""
        answer = self._request({
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {
                    "role": "user",
                    "content": (
                        "PROJECT CONTEXT:\n"
                        f"{project_context[:24000]}\n\n"
                        "DEVELOPMENT REQUEST:\n"
                        f"{prompt.strip()}\n\n"
                        f"{plan_instructions}"
                    ),
                },
            ],
            "format": "json",
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "num_ctx": 4096,
                "num_predict": 900,
                "temperature": 0.1,
            },
        })

        try:
            plan = json.loads(answer)
        except json.JSONDecodeError as exc:
            raise RuntimeError("The AI returned an invalid development plan.") from exc

        if not isinstance(plan, dict) or not isinstance(plan.get("summary"), str):
            raise RuntimeError("The AI returned an incomplete development plan.")
        files = plan.get("files")
        if not isinstance(files, list) or len(files) > 3:
            raise RuntimeError("The AI plan contains an invalid file list.")

        validated = []
        seen = set()
        for item in files:
            if not isinstance(item, dict):
                raise RuntimeError("The AI plan contains an invalid file entry.")
            path = self._validate_path(item.get("path"))
            action = item.get("action")
            if action not in {"create", "replace"}:
                raise RuntimeError(f"Unsupported planned action for {path}.")
            if path.casefold() in seen:
                raise RuntimeError(f"The AI planned the same file more than once: {path}")
            seen.add(path.casefold())
            reason = item.get("reason", "")
            if not isinstance(reason, str):
                reason = ""
            validated.append({
                "path": path,
                "action": action,
                "reason": reason,
            })

        return {"summary": plan["summary"], "files": validated}

    @staticmethod
    def _source_system_instructions(path, retry=False):
        """Use a strict target-language prompt, strengthened after invalid output."""
        suffix = PurePosixPath(path.replace("\\\\", "/")).suffix.lower()
        if suffix == ".tsx":
            if retry:
                return """STRICT TSX SOURCE-ONLY MODE.
Return the complete contents of one .tsx source file.
Your response must be raw TypeScript React code, not a JSON object.
The very first non-whitespace characters must be "import", "export", or a TypeScript declaration.
Do not emit an opening brace for JSON. Do not emit keys such as summary, changes, path, action, or content.
Do not quote or serialize the source code. Do not include Markdown fences.
Implement a React counter using useState<number>(0), showing the count and three buttons:
Increment adds one, Decrement subtracts one, Reset sets the count to zero.
Use valid, balanced TSX and conventional indentation.
Output code only."""
            return """You are an expert React and TypeScript code generator.
Your ONLY task is to write the complete source code for the requested .tsx file.
Return raw TSX source code only. Never output Python syntax, JSON, a plan, metadata, an explanation, or Markdown fences.
The response must start with an import, export, or TypeScript declaration.
Use a React functional component. For a counter, use useState<number>(0), display the count, and provide Increment, Decrement, and Reset buttons with the requested behavior.
Use valid, balanced JSX and conventional indentation."""
        if suffix in {".ts", ".jsx", ".js"}:
            language = {
                ".ts": "TypeScript",
                ".jsx": "JavaScript React (JSX)",
                ".js": "JavaScript",
            }[suffix]
            return (
                f"You are an expert {language} source-code generator. "
                f"Write only complete, valid {language} source code for the requested {suffix} file. "
                "You are not MyDev AI or a Python developer. Never output Python, JSON, plans, "
                "explanations, or instructions. Do not mention the development process."
            )
        return SYSTEM_INSTRUCTIONS

    def stream_file_content(self, prompt, project_context, change, retry=False):
        """Yield source-code fragments directly from Ollama's streaming response."""
        path = change["path"]
        action = change["action"]
        reason = change.get("reason", "")

        suffix = PurePosixPath(path.replace("\\\\", "/")).suffix.lower()
        if suffix == ".tsx":
            language_rules = """
TSX IMPLEMENTATION RULES:
- Implement the original request as a React functional component.
- For a counter, use React useState<number>(0) and display the current count.
- Render three accessible buttons labelled Increment, Decrement, and Reset.
- Increment adds one, Decrement subtracts one, and Reset sets the count to zero.
- Follow existing React import and styling conventions when available.
- Use valid JSX with balanced tags, braces, and parentheses.
- Use spaces for indentation and align sibling statements.
- Do not write Python, Kotlin, Java, CLI loops, or MyDev AI implementation code.
- Return only the complete TSX source file.
"""
        elif suffix in {".ts", ".jsx", ".js"}:
            language_rules = """
SOURCE IMPLEMENTATION RULES:
- Implement the original request using only the target file's language.
- Follow existing project architecture and conventions.
- Use conventional, readable formatting and correct syntax.
- Never include Python, Kotlin, Java, CLI loops, or MyDev AI implementation code.
- Return only the complete source file.
"""
        else:
            language_rules = """
IMPLEMENTATION RULES:
- Implement the original request in the target file's language.
- Follow existing project architecture and conventions.
- Return the complete source file with correct syntax.
"""

        generation_context = self._exclude_target_file_context(
            project_context,
            path,
        )

        user_message = f"""
PROJECT CONTEXT:
{generation_context[:24000]}

The existing contents of the target file, if any, are intentionally excluded.
Do not reproduce a previous development plan, file list, or JSON metadata as
source code. Generate the actual implementation required by the original request.

ORIGINAL USER REQUEST:
{prompt.strip()}

FILE TO GENERATE:
{path}

REQUIRED ACTION:
{action}

WHY THIS FILE IS INCLUDED:
{reason}

Generate the complete contents of this one file now.

LANGUAGE LOCK:
- Determine the required language strictly from the target file extension.
- For .tsx, output TypeScript React source with valid JSX/TSX syntax only.
- For .ts, output TypeScript source only.
- For .jsx, output JavaScript React source with valid JSX syntax only.
- For .js, output JavaScript source only.
- Never output Python, Kotlin, Java, or MyDev AI orchestration code into these files.
- Do not copy implementation code from project context unless it belongs in this target file and uses the target language.

{language_rules}"""

        request = urllib.request.Request(
            url=f"{self.host}/api/chat",
            data=json.dumps({
                "model": self.model,
                "messages": [
                    {
                        "role": "system",
                        "content": self._source_system_instructions(path),
                    },
                    {"role": "user", "content": user_message},
                ],
                "stream": True,
                "keep_alive": "5m",
                "options": {
                    "num_ctx": 4096,
                    "num_predict": 3000,
                    "temperature": 0.1,
                },
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        received = False
        completed = False
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                for raw_line in response:
                    if not raw_line.strip():
                        continue
                    try:
                        packet = json.loads(raw_line.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        raise RuntimeError("Ollama returned an invalid streaming response.") from exc

                    if not isinstance(packet, dict):
                        raise RuntimeError("Ollama returned an invalid streaming packet.")
                    if packet.get("error"):
                        raise RuntimeError(f"Ollama streaming error: {packet['error']}")

                    message = packet.get("message", {})
                    fragment = message.get("content", "") if isinstance(message, dict) else ""
                    if fragment:
                        if not isinstance(fragment, str):
                            raise RuntimeError("Ollama streamed invalid source content.")
                        received = True
                        yield fragment

                    if packet.get("done") is True:
                        completed = True
                        if packet.get("done_reason") == "length":
                            raise RuntimeError(
                                f"Ollama stopped before completing {path}; "
                                "the model reached its output limit."
                            )

            if not completed:
                raise RuntimeError(
                    f"Ollama's stream ended before completion for {path}."
                )
            if not received:
                raise RuntimeError(f"Ollama returned no source code for {path}.")

        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Ollama HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError("Cannot connect to Ollama. Make sure Ollama is running.") from exc
        except (socket.timeout, TimeoutError) as exc:
            raise RuntimeError("The local AI streaming request timed out.") from exc

    def propose_changes(self, prompt, project_context):

        if not prompt or not prompt.strip():
            raise ValueError(
                "Enter a development request."
            )

        if not project_context:

            raise ValueError(
                "Project context is required for development requests."
            )

        user_message = (
            "PROJECT CONTEXT:\n"
            f"{project_context[:24000]}\n\n"
            "DEVELOPMENT REQUEST:\n"
            f"{prompt.strip()}\n\n"
            f"{CHANGE_FORMAT_INSTRUCTIONS}"
        )

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        SYSTEM_INSTRUCTIONS
                        + "\n\n"
                        + CHANGE_FORMAT_INSTRUCTIONS
                    )
                },
                {
                    "role": "user",
                    "content": user_message
                }
            ],
            "format": "json",
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "num_ctx": 4096,
                "num_predict": 2500,
                "temperature": 0.1
            }
        }

        answer = self._request(payload)

        proposal = self._parse_proposal(answer)

        # Validate all proposed files.
        # Regenerate only the file that fails validation.

        for attempt in range(
            1,
            MAX_REGENERATION_ATTEMPTS + 1
        ):

            invalid = self._find_invalid_python(
                proposal["changes"]
            )

            if invalid is None:
                return proposal

            invalid_index, error_message = invalid

            original_change = proposal["changes"][invalid_index]

            try:

                regenerated = self._regenerate_invalid_file(
                    original_change,
                    error_message,
                    attempt
                )

            except (ValueError, RuntimeError, OSError) as exc:

                raise RuntimeError(
                    f"Could not regenerate "
                    f"{original_change['path']}: {exc}"
                ) from exc

            proposal["changes"][invalid_index] = regenerated

        # Final validation after all regeneration attempts.

        invalid = self._find_invalid_python(
            proposal["changes"]
        )

        if invalid is not None:

            _, error_message = invalid

            raise RuntimeError(
                "The generated files are still invalid after "
                f"{MAX_REGENERATION_ATTEMPTS} regeneration attempts. "
                f"No files were saved. {error_message}"
            )

        return proposal

    def reset_conversation(self):
        self.history.clear()

    def get_model(self):
        return self.model

    def get_host(self):
        return self.host

    def test_connection(self):

        request = urllib.request.Request(
            url=f"{self.host}/api/tags",
            method="GET"
        )

        try:

            with urllib.request.urlopen(
                request,
                timeout=10
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            models = result.get("models", [])

            available_models = [
                model.get("name", "")
                for model in models
            ]

            if self.model not in available_models:

                return (
                    False,
                    f"Model '{self.model}' was not found. "
                    f"Run: ollama pull {self.model}"
                )

            return True, "Ollama connection successful."

        except Exception as exc:
            return False, str(exc)
