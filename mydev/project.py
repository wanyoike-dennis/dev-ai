import ast
import os
import re
from pathlib import Path


IGNORED_DIRECTORIES = {
    ".git", ".venv", "venv", "env", "node_modules",
    "__pycache__", ".idea", ".gradle", "build", "dist",
    "target", ".next", ".expo", ".pytest_cache",
    ".mypy_cache", ".ruff_cache",
}

IGNORED_FILES = {
    ".env", ".env.local", ".env.production",
    ".env.development", "id_rsa", "id_ed25519",
}

IGNORED_SUFFIXES = {
    ".pyc", ".pyo", ".png", ".jpg", ".jpeg", ".gif",
    ".webp", ".svg", ".ico", ".pdf", ".zip", ".jar",
    ".apk", ".aab", ".db", ".sqlite", ".sqlite3",
    ".class", ".so", ".dll", ".exe", ".p12", ".pfx",
    ".pem", ".key",
}

SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html",
    ".css", ".scss", ".java", ".kt", ".kts", ".dart",
    ".go", ".rs", ".php", ".sql", ".json", ".xml",
    ".yaml", ".yml", ".toml", ".md", ".gradle",
}

IMPORTANT_FILES = {
    "package.json", "tsconfig.json", "vite.config.js",
    "vite.config.ts", "next.config.js", "next.config.ts",
    "pyproject.toml", "requirements.txt", "readme.md",
    "build.gradle", "build.gradle.kts", "settings.gradle",
    "settings.gradle.kts", "androidmanifest.xml",
}

MAX_FILE_SIZE = 300_000
MAX_INDEX_FILES = 500
MAX_CONTEXT_CHARACTERS = 24_000

# These words describe the shape of a coding task rather than the project
# domain. Matching them against declarations pulls unrelated classes and
# helper methods into context for otherwise standalone file-generation tasks.
GENERIC_RELEVANCE_TERMS = {
    "blank", "class", "classes", "containing", "contains", "create",
    "created", "creating", "each", "file", "files", "function",
    "functions", "include", "includes", "including", "line", "lines",
    "method", "methods", "name", "named", "new", "one", "python",
    "statement", "statements", "three", "two", "with", "between",
}


class ProjectInspector:

    def __init__(self):
        self.workspace = None
        self._index_cache = None

    # --------------------------------------------------
    # WORKSPACE
    # --------------------------------------------------

    def set_workspace(self, path):
        workspace = Path(path).expanduser().resolve()

        if not workspace.exists():
            raise FileNotFoundError(
                f"Workspace does not exist: {workspace}"
            )

        if not workspace.is_dir():
            raise NotADirectoryError(
                f"Workspace is not a directory: {workspace}"
            )

        self.workspace = workspace
        self._invalidate_index()

        return workspace

    def get_workspace(self):
        return self.workspace

    def _invalidate_index(self):
        self._index_cache = None

    # --------------------------------------------------
    # FILE DISCOVERY
    # --------------------------------------------------

    def get_files(self, maximum=100):
        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

        discovered = []

        for root, directories, filenames in os.walk(self.workspace):
            directories[:] = sorted(
                directory
                for directory in directories
                if directory.lower() not in IGNORED_DIRECTORIES
            )

            for filename in sorted(filenames):
                if filename.lower() in IGNORED_FILES:
                    continue

                file_path = Path(root) / filename

                if file_path.suffix.lower() in IGNORED_SUFFIXES:
                    continue

                if (
                    file_path.suffix.lower() not in SOURCE_EXTENSIONS
                    and filename.lower() not in IMPORTANT_FILES
                ):
                    continue

                try:
                    if file_path.stat().st_size > MAX_FILE_SIZE:
                        continue
                except OSError:
                    continue

                discovered.append(file_path)

                if len(discovered) >= maximum:
                    return discovered

        return discovered

    # --------------------------------------------------
    # TECHNOLOGY DETECTION
    # --------------------------------------------------

    def detect_technologies(self):
        if self.workspace is None:
            return ["No workspace selected"]

        technologies = set()
        files = self.get_files(maximum=MAX_INDEX_FILES)

        filenames = {
            file_path.name.lower()
            for file_path in files
        }

        extensions = {
            file_path.suffix.lower()
            for file_path in files
        }

        if ".py" in extensions:
            technologies.add("Python")

        if extensions.intersection({".js", ".jsx", ".ts", ".tsx"}):
            technologies.add("JavaScript / TypeScript")

        if filenames.intersection({
            "package.json", "vite.config.js", "vite.config.ts",
            "next.config.js", "next.config.ts",
        }):
            technologies.add("Node.js")

        if extensions.intersection({".jsx", ".tsx"}):
            technologies.add("React")

        if any("vite.config" in name for name in filenames):
            technologies.add("Vite")

        if any("next.config" in name for name in filenames):
            technologies.add("Next.js")

        if extensions.intersection({".kt", ".kts", ".java"}):
            technologies.add("Kotlin / Java")

        if ".dart" in extensions:
            technologies.add("Dart / Flutter")

        if ".go" in extensions:
            technologies.add("Go")

        if ".rs" in extensions:
            technologies.add("Rust")

        if ".php" in extensions:
            technologies.add("PHP")

        if filenames.intersection({
            "build.gradle", "build.gradle.kts",
            "settings.gradle", "settings.gradle.kts",
        }):
            technologies.add("Gradle")

        if filenames.intersection({"pyproject.toml", "requirements.txt"}):
            technologies.add("Python project configuration")

        if not technologies:
            technologies.add("General software project")

        return sorted(technologies)

    # --------------------------------------------------
    # FILE READING
    # --------------------------------------------------

    def read_file(self, path):
        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

        file_path = (self.workspace / path).resolve()

        try:
            file_path.relative_to(self.workspace)
        except ValueError:
            raise ValueError("File is outside the selected workspace.")

        if not file_path.is_file():
            raise FileNotFoundError(
                f"File does not exist: {path}"
            )

        if file_path.name.lower() in IGNORED_FILES:
            raise PermissionError("This file is protected.")

        if any(
            part.lower() in IGNORED_DIRECTORIES
            for part in file_path.relative_to(self.workspace).parts
        ):
            raise PermissionError(
                "This file is inside an ignored directory."
            )

        if file_path.suffix.lower() in IGNORED_SUFFIXES:
            raise PermissionError(
                "This file type cannot be inspected."
            )

        if file_path.stat().st_size > MAX_FILE_SIZE:
            raise ValueError("File is too large to inspect.")

        content = file_path.read_text(
            encoding="utf-8",
            errors="replace",
        )

        return content[:MAX_FILE_SIZE]

    def _relative(self, file_path):
        return file_path.relative_to(self.workspace).as_posix()

    # --------------------------------------------------
    # PYTHON SYMBOL EXTRACTION
    # --------------------------------------------------

    @staticmethod
    def _python_symbols(content):
        result = {
            "classes": [],
            "functions": [],
            "imports": [],
        }

        try:
            tree = ast.parse(content)
        except (SyntaxError, ValueError, TypeError):
            return result

        # Only inspect declarations at module level and direct
        # methods inside top-level classes. Do not report helper
        # classes or nested functions inside method implementations.
        for node in tree.body:

            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result["functions"].append(node.name)

            elif isinstance(node, ast.ClassDef):
                result["classes"].append(node.name)

                for child in node.body:
                    if isinstance(
                        child,
                        (ast.FunctionDef, ast.AsyncFunctionDef),
                    ):
                        result["functions"].append(
                            f"{node.name}.{child.name}"
                        )

        # Imports are collected throughout the file, including
        # imports inside functions and classes.
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    result["imports"].append(alias.name)

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    result["imports"].append(node.module)

        for key in result:
            result[key] = sorted(set(result[key]))

        return result

    # --------------------------------------------------
    # GENERIC SYMBOL EXTRACTION
    # --------------------------------------------------

    @staticmethod
    def _generic_symbols(content, extension):
        result = {
            "classes": [],
            "functions": [],
            "imports": [],
        }

        class_patterns = [
            r"\bclass\s+([A-Za-z_$][\w$]*)",
            r"\binterface\s+([A-Za-z_$][\w$]*)",
            r"\benum\s+([A-Za-z_$][\w$]*)",
            r"\bstruct\s+([A-Za-z_$][\w$]*)",
        ]

        function_patterns = [
            r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(",
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>",
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?[A-Za-z_$][\w$]*\s*=>",
            r"\b(?:public|private|protected|static|async|override|final|suspend|open|internal|fun|def)\s+([A-Za-z_$][\w$]*)\s*\(",
        ]

        import_patterns = [
            r"\bimport\s+.*?\s+from\s+['\"]([^'\"]+)['\"]",
            r"\bimport\s+['\"]([^'\"]+)['\"]",
            r"\brequire\(\s*['\"]([^'\"]+)['\"]\s*\)",
            r"\bfrom\s+([A-Za-z_][\w.]*)\s+import\b",
            r"\bimport\s+([A-Za-z_][\w.]*)",
        ]

        for pattern in class_patterns:
            result["classes"].extend(
                re.findall(pattern, content)
            )

        for pattern in function_patterns:
            result["functions"].extend(
                re.findall(pattern, content)
            )

        for pattern in import_patterns:
            result["imports"].extend(
                re.findall(pattern, content)
            )

        for key in result:
            result[key] = sorted(set(result[key]))

        return result

    # --------------------------------------------------
    # FILE ANALYSIS
    # --------------------------------------------------

    def _analyse_file(self, file_path):
        relative_path = self._relative(file_path)

        try:
            content = self.read_file(relative_path)
        except (OSError, ValueError, PermissionError):
            return None

        extension = file_path.suffix.lower()

        if extension == ".py":
            symbols = self._python_symbols(content)
        else:
            symbols = self._generic_symbols(content, extension)

        return {
            "path": relative_path,
            "extension": extension,
            "size": len(content),
            "classes": symbols["classes"],
            "functions": symbols["functions"],
            "imports": symbols["imports"],
            "important": file_path.name.lower() in IMPORTANT_FILES,
        }

    # --------------------------------------------------
    # PROJECT INDEX
    # --------------------------------------------------

    def build_index(self, refresh=False):
        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

        if self._index_cache is not None and not refresh:
            return self._index_cache

        index = []

        files = self.get_files(maximum=MAX_INDEX_FILES)

        for file_path in files:
            item = self._analyse_file(file_path)

            if item is not None:
                index.append(item)

        self._index_cache = index
        return index

    # --------------------------------------------------
    # REQUEST TOKENIZATION
    # --------------------------------------------------

    @staticmethod
    def _tokens(text):
        if not text:
            return set()

        # Match natural-language terms against snake_case and camelCase
        # file names and symbols without treating underscores as token content.
        normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)

        return {
            token.lower()
            for token in re.findall(r"[A-Za-z0-9]+", normalized)
            if len(token) > 1
        }

    # --------------------------------------------------
    # FILE RELEVANCE SCORING
    # --------------------------------------------------

    def _score_file(self, item, request):
        # A filename mentioned as the requested output is not evidence that
        # the user wants similarly named project files included as context.
        request_without_filenames = re.sub(
            r"(?<![A-Za-z0-9_])(?:[A-Za-z0-9_.-]+[\\/])*"
            r"[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,10}\b",
            " ",
            request,
        )
        request_tokens = (
            self._tokens(request_without_filenames)
            - GENERIC_RELEVANCE_TERMS
        )

        if not request_tokens:
            return 0

        testing_terms = {
            "test", "tests", "testing", "unittest",
            "pytest", "coverage",
        }
        is_testing_request = bool(
            request_tokens.intersection(testing_terms)
        )

        path_parts = [
            part.lower()
            for part in Path(item["path"]).parts
        ]
        is_test_file = any(
            part in {"test", "tests", "spec", "specs"}
            or part.startswith(("test_", "test.", "spec_", "spec."))
            for part in path_parts
        )

        # Test files are useful context when the user asks to work on tests.
        # Generic words such as "class" and "method" should not pull them in.
        if is_test_file and not is_testing_request:
            return 0

        # File extensions describe the language, not the file's relevance.
        # Compare request terms against the path without its final suffix.
        path_without_extension = str(
            Path(item["path"]).with_suffix("")
        )
        path_tokens = self._tokens(path_without_extension)

        symbol_tokens = self._tokens(
            " ".join(item["classes"] + item["functions"])
        )

        import_tokens = self._tokens(" ".join(item["imports"]))

        score = 0
        score += len(request_tokens & path_tokens) * 8
        score += len(request_tokens & symbol_tokens) * 6
        score += len(request_tokens & import_tokens) * 2

        if item["important"]:
            score += 3

        # Testing requests should favour existing test files.
        if is_testing_request and is_test_file:
            score += 10

        return score

    # --------------------------------------------------
    # LOCAL IMPORT DEPENDENCIES
    # --------------------------------------------------

    def _local_module_matches(self, module, index):
        if not module:
            return []

        normalized_module = module.strip().replace("\\", "/")

        if not normalized_module:
            return []

        if normalized_module.startswith("."):
            normalized_module = normalized_module.lstrip(".")

        module_parts = (
            normalized_module.replace("/", ".").split(".")
        )
        module_name = module_parts[-1].lower()

        matches = []

        for item in index:
            path = item["path"]
            filename = Path(path).stem.lower()
            relative = path.replace("\\", "/").lower()

            if filename == module_name:
                matches.append(item)

            elif relative.endswith(
                normalized_module.lower().replace(".", "/")
            ):
                matches.append(item)

        return matches

    # --------------------------------------------------
    # RELEVANT FILE DISCOVERY
    # --------------------------------------------------

    def get_relevant_files(
        self,
        request,
        maximum=12,
        refresh_index=False,
    ):
        index = self.build_index(refresh=refresh_index)

        scored = []

        for item in index:
            score = self._score_file(item, request)

            if score > 0:
                scored.append((score, item))

        scored.sort(
            key=lambda entry: (
                entry[0],
                entry[1]["important"],
            ),
            reverse=True,
        )

        selected = []
        selected_paths = set()

        def add_item(item):
            path = item["path"]

            if path in selected_paths:
                return

            if len(selected) >= maximum:
                return

            selected.append(item)
            selected_paths.add(path)

        # Reserve room for dependencies and configuration.
        direct_limit = max(1, maximum - 2)

        for _, item in scored:
            if len(selected) >= direct_limit:
                break
            add_item(item)

        # Include local dependencies of directly relevant files.
        original_selection = list(selected)

        for item in original_selection:
            for module in item["imports"]:
                dependencies = self._local_module_matches(
                    module,
                    index,
                )

                for dependency in dependencies:
                    add_item(dependency)

                    if len(selected) >= maximum:
                        break

                if len(selected) >= maximum:
                    break

            if len(selected) >= maximum:
                break

        # Include important project configuration where possible.
        for item in index:
            if item["important"]:
                add_item(item)

            if len(selected) >= maximum:
                break

        # Fill any remaining slots with the next most relevant files.
        for _, item in scored:
            add_item(item)

            if len(selected) >= maximum:
                break

        return selected

    # --------------------------------------------------
    # RELEVANT PROJECT CONTEXT
    # --------------------------------------------------

    def get_relevant_context(
        self,
        request,
        maximum_files=12,
        maximum_characters=MAX_CONTEXT_CHARACTERS,
        refresh_index=False,
    ):
        if self.workspace is None:
            raise RuntimeError("Select a workspace first.")

        technologies = self.detect_technologies()

        relevant_files = self.get_relevant_files(
            request,
            maximum=maximum_files,
            refresh_index=refresh_index,
        )

        sections = [
            "PROJECT TECHNOLOGIES:\n" + ", ".join(technologies),
            "USER REQUEST:\n" + request,
            "RELEVANT PROJECT FILES:",
        ]

        total_characters = sum(len(section) for section in sections)

        for item in relevant_files:
            try:
                content = self.read_file(item["path"])
            except (OSError, ValueError, PermissionError):
                continue

            symbols = []

            if item["classes"]:
                symbols.append(
                    "Classes: " + ", ".join(item["classes"])
                )

            if item["functions"]:
                symbols.append(
                    "Functions: " + ", ".join(item["functions"])
                )

            if item["imports"]:
                symbols.append(
                    "Imports: " + ", ".join(item["imports"])
                )

            metadata = "\n".join(symbols)

            section = (
                f"\n\nFILE: {item['path']}\n"
                f"{metadata}\n"
                f"CONTENT:\n{content}"
            )

            remaining = maximum_characters - total_characters

            if len(section) > remaining:
                if remaining > 300:
                    sections.append(section[:remaining])
                break

            sections.append(section)
            total_characters += len(section)

        return "\n".join(sections)

    # --------------------------------------------------
    # PROJECT INSPECTION
    # --------------------------------------------------

    def inspect(self):
        if self.workspace is None:
            return "No workspace selected."

        index = self.build_index(refresh=True)
        technologies = self.detect_technologies()

        lines = [
            "=" * 60,
            "PROJECT INSPECTION",
            "=" * 60,
            f"\nWorkspace: {self.workspace}",
            "\nDETECTED TECHNOLOGIES:",
        ]

        for technology in technologies:
            lines.append(f"  - {technology}")

        lines.append(f"\nINDEXED FILES: {len(index)}")
        lines.append("\nPROJECT FILE ANALYSIS:")

        for item in index:
            lines.append(f"\n[{item['path']}]")

            if item["important"]:
                lines.append("  Important configuration file")

            if item["classes"]:
                lines.append(
                    "  Classes: " + ", ".join(item["classes"])
                )

            if item["functions"]:
                lines.append(
                    "  Functions: " + ", ".join(item["functions"])
                )

            if item["imports"]:
                lines.append(
                    "  Imports: " + ", ".join(item["imports"])
                )

        lines.extend([
            "\n" + "=" * 60,
            "INSPECTION COMPLETED",
            "=" * 60,
        ])

        return "\n".join(lines)
