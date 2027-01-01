import pyautogui
import re
from pathlib import Path

from mydev.ai_engine import AIEngine
from mydev.computer import Computer
from mydev.project import ProjectInspector
from mydev.file_manager import FileManager
from mydev.terminal import TerminalManager
from mydev.streaming import normalize_escaped_newlines, strip_markdown_fences, unwrap_serialized_source
from mydev.live_save import save_streamed_editor_file


MAX_REPAIR_ATTEMPTS = 2


HELP = """
==================================================
                 MYDEV AI
          LOCAL SOFTWARE DEVELOPMENT
==================================================

AI:
  ask <instruction>       Ask MyDev AI
  develop <instruction>   Develop, test and fix code
  reset                   Clear conversation history
  model                   Show local AI model
  test                    Test Ollama connection

PROJECT:
  workspace <path>        Select project directory
  inspect                 Analyse project structure
  files                   List project files
  read <file>             Read a project file
  write <file>            Create or edit a project file

TERMINAL:
  run <command>           Execute an approved project command

DESKTOP:
  code                    Enter multiline code mode
  type <code>             Type code using keyboard events
  keys <text>             Type text using keyboard events
  press <key>             Press a key
  hotkey <keys>           Keyboard shortcut
  focus                   Focus VS Code
  wait [seconds]          Wait
  screenshot              Capture the screen

GENERAL:
  help                    Show commands
  quit                    Exit MyDev AI

Multiline input:
  Type END alone on a line to finish.

Emergency stop:
  Move the mouse to the top-left corner.
"""


def read_multiline(title):
    print(f"\n{title}")
    print("Type END alone on a line to finish.\n")
    lines = []
    while True:
        try:
            line = input()
            if line.strip().upper() == "END":
                break
            lines.append(line)
        except KeyboardInterrupt:
            print("\nInput cancelled.")
            return None
    return "\n".join(lines)


def confirm(message):
    answer = input(f"\n{message} (y/n): ").strip().lower()
    return answer in {"y", "yes"}


def extract_protected_paths(instruction):
    """Extract files the user explicitly forbids the agent from changing."""
    patterns = (
        r"\bdo not\s+(?:modify|change|edit|overwrite|touch)\s+([^\n;]+)",
        r"\bdon't\s+(?:modify|change|edit|overwrite|touch)\s+([^\n;]+)",
        r"\bleave\s+([^\n;]+?)\s+(?:unchanged|as\s+is)",
    )
    protected = set()
    for pattern in patterns:
        for match in re.finditer(pattern, instruction, flags=re.IGNORECASE):
            candidate = match.group(1).strip()
            candidate = re.sub(r"^(?:the\s+)?(?:file\s+)?", "", candidate, flags=re.IGNORECASE)
            candidate = candidate.strip().strip("`\"' ")
            candidate = re.split(r"\s+(?:but|and|while|because)\s+", candidate, maxsplit=1, flags=re.IGNORECASE)[0]
            candidate = candidate.rstrip(".,:!?) ]}")
            if candidate and re.search(r"[A-Za-z0-9_.*-]", candidate):
                protected.add(candidate.replace("\\", "/").casefold())
    return protected


def is_protected_path(path, protected_paths):
    normalized = str(path).replace("\\", "/").strip("/").casefold()
    basename = normalized.rsplit("/", 1)[-1]
    for protected in protected_paths:
        if normalized == protected or basename == protected:
            return True
        if "/" in protected and normalized.endswith("/" + protected):
            return True
    return False


def apply_proposal(proposal, file_manager, protected_paths=None):
    """Apply AI changes after reconciling actions and enforcing user exclusions."""
    protected_paths = protected_paths or set()
    changes = proposal["changes"]
    applied = 0
    rejected = 0
    skipped = 0

    for index, change in enumerate(changes, start=1):
        path = change["path"]
        proposed_action = str(change["action"]).strip().lower()
        content = change["content"]

        if is_protected_path(path, protected_paths):
            print(f"Blocked: {path} is protected by your original instruction.")
            skipped += 1
            continue

        print("\n" + "=" * 60)
        print(f"CHANGE {index} OF {len(changes)}")
        print("=" * 60)

        if proposed_action not in {"create", "replace"}:
            print(f"Cannot apply this change: unsupported AI action '{proposed_action}'.")
            skipped += 1
            continue

        try:
            # The actual workspace state is authoritative, not the model's guess.
            action = file_manager.get_write_action(path)
            if action != proposed_action:
                print(
                    "\nCorrecting AI-proposed action: "
                    f"{proposed_action.upper()} -> {action.upper()}"
                )
            validation = file_manager.validate_write(path, action)
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"Cannot apply this change: {exc}")
            skipped += 1
            continue

        print(f"Action: {action.upper()}")
        print(f"File: {path}")
        print(f"Content size: {len(content)} characters")
        if action == "replace":
            print("An existing file will be backed up before replacement.")
        else:
            print("A new file will be created.")

        print("\nPROPOSED COMPLETE FILE CONTENT")
        print("-" * 60)
        print(content)
        print("-" * 60)

        if not confirm(f"Approve this {action} operation?"):
            print("Change rejected.")
            rejected += 1
            continue

        try:
            saved_path = file_manager.write_file(
                validation["path"],
                content,
                allow_overwrite=(action == "replace"),
                expected_action=action
            )
            print(f"\nSaved successfully: {saved_path}")
            if file_manager.last_backup:
                print("Previous version backed up to: " f"{file_manager.last_backup}")
            applied += 1
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"Could not apply change: {exc}")
            skipped += 1

    return {"applied": applied, "rejected": rejected, "skipped": skipped}



def write_ready_code_live(file_manager, computer, relative_path, content):
    """Type user-supplied source into VS Code and verify the exact saved file."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("No source code was supplied.")

    content_size = len(content.encode("utf-8"))
    if content_size > file_manager.max_write_bytes:
        raise ValueError(
            f"Source is too large ({content_size} bytes; "
            f"limit is {file_manager.max_write_bytes} bytes)."
        )

    action = file_manager.get_write_action(relative_path)
    validation = file_manager.validate_write(relative_path, action)
    file_manager.last_backup = None

    try:
        if action == "create":
            file_manager.create_empty_file(relative_path)
        else:
            file_manager.backup_file(relative_path)

        computer.prepare_file_for_stream(
            relative_path,
            exists=True,
            workspace=file_manager.get_workspace(),
        )
        print("\\nTyping your supplied source into VS Code. Keep the editor focused.")
        computer.type_code_stream(iter([content]))
        saved_path = save_streamed_editor_file(
            computer, file_manager, validation["path"], content
        )
        return {"path": saved_path, "action": action, "backup": file_manager.last_backup}
    except Exception:
        if action == "create":
            try:
                file_manager.remove_empty_file(relative_path)
            except (ValueError, OSError, RuntimeError):
                pass
        raise

def run_checks(terminal, selected_checks=None):
    checks = selected_checks if selected_checks is not None else terminal.suggest_checks()
    if not checks:
        print("\nNo supported automated checks were detected.")
        return []

    results = []
    print("\nAUTOMATED VERIFICATION")
    print("=" * 60)
    for check in checks:
        print(f"\nCheck: {check['name']}")
        print(f"Purpose: {check['reason']}")
        print(f"Command: {check['command']}")

        if not confirm("Run this verification command?"):
            print("Verification skipped.")
            results.append({
                "check": check,
                "success": False,
                "skipped": True,
                "output": "User skipped this verification."
            })
            continue

        result = terminal.run(check["command"])
        print("\nVERIFICATION RESULT")
        print("-" * 60)
        print(result["output"])
        print("-" * 60)
        print(f"{check['name']}: {'PASSED' if result['success'] else 'FAILED'}")
        results.append({
            "check": check,
            "success": result["success"],
            "skipped": False,
            "output": result["output"]
        })
    return results


def identify_failed_source_paths(output, workspace):
    """Resolve source paths named by compiler and Python syntax tracebacks."""
    workspace = Path(workspace).resolve()
    candidates = re.findall(
        r"Error compiling ['\"]([^'\"]+)['\"]",
        output,
        flags=re.IGNORECASE,
    )

    if not candidates and re.search(r"(?:SyntaxError|IndentationError|TabError)", output):
        traceback_files = re.findall(
            r'File ["\']([^"\']+)["\'], line \d+',
            output,
        )
        if traceback_files:
            # The final frame immediately associated with a syntax error is
            # the source Python could not compile, not the importing test.
            candidates = [traceback_files[-1]]

    resolved = []
    for candidate in candidates:
        path = Path(candidate)
        if path.is_absolute():
            try:
                relative = path.resolve().relative_to(workspace)
            except (OSError, ValueError):
                continue
        else:
            relative = Path(str(candidate).replace("\\", "/"))
        normalized = relative.as_posix()
        if normalized.startswith("../") or normalized == "..":
            continue
        target = (workspace / relative).resolve()
        try:
            target.relative_to(workspace)
        except ValueError:
            continue
        if target.is_file() and normalized not in resolved:
            resolved.append(normalized)
    return resolved


def repair_failed_check(ai, inspector, file_manager, computer, failed_check, attempt, original_instruction, protected_paths):
    print("\nMyDev AI is analysing the verification failure...")
    failed_paths = identify_failed_source_paths(
        failed_check["output"],
        file_manager.get_workspace(),
    )
    repair_instruction = f"""
The project has a failed automated verification.

FAILED CHECK:
{failed_check['check']['name']}

COMMAND:
{failed_check['check']['command']}

ERROR OUTPUT:
{failed_check['output']}

REPAIR ATTEMPT:
{attempt} of {MAX_REPAIR_ATTEMPTS}

ORIGINAL USER REQUEST:
{original_instruction}

FILES THE USER EXPLICITLY PROHIBITED FROM CHANGING:
{", ".join(sorted(protected_paths)) if protected_paths else "None explicitly identified"}

FILES DIRECTLY IDENTIFIED BY THE VERIFICATION ERROR:
{", ".join(failed_paths) if failed_paths else "No source path could be identified automatically."}

TASK:
Analyse the failure and propose the smallest necessary code correction.

IMPORTANT:
- Inspect the supplied project context.
- Fix the actual cause of the failure.
- Preserve existing working functionality.
- The original user request and all its constraints remain binding during repair.
- NEVER propose changes to any file listed as protected above.
- When a failing source path is listed above, propose changes ONLY to those exact paths.
- Do not replace a test file merely because it imports the file that actually failed to compile.
- Fix test expectations when they conflict with the existing implementation contract; do not change production code merely to satisfy an incorrect test expectation.
- Do not modify environment files or secrets.
- Do not delete files.
- Return complete replacement file contents.
- If the failure is caused by a missing dependency, external service,
  configuration, or environment issue that cannot safely be fixed
  through source files, explain this in the summary and return no changes.
"""
    return stream_and_apply_plan(
        ai,
        inspector,
        file_manager,
        computer,
        repair_instruction,
        protected_paths,
        required_paths=failed_paths or None,
    )


def stream_and_apply_plan(
    ai, inspector, file_manager, computer, instruction, protected_paths,
    required_paths=None,
):
    """Generate each planned file as an Ollama stream and type it into VS Code."""
    print("\nMyDev AI is analysing your project...")
    project_context = inspector.get_relevant_context(
        instruction,
        refresh_index=True,
    )
    print("Preparing a file plan...")
    plan = ai.plan_changes(instruction, project_context)

    if required_paths:
        allowed = {
            str(path).replace("\\", "/").strip("/").casefold()
            for path in required_paths
        }
        rejected_paths = [
            change["path"]
            for change in plan["files"]
            if str(change["path"]).replace("\\", "/").strip("/").casefold()
            not in allowed
        ]
        if rejected_paths:
            print(
                "\nBlocked repair targets not named by the verification error: "
                + ", ".join(rejected_paths)
            )
        plan["files"] = [
            change for change in plan["files"]
            if str(change["path"]).replace("\\", "/").strip("/").casefold()
            in allowed
        ]

    print("\nDEVELOPMENT PLAN")
    print("=" * 60)
    print(plan["summary"])
    print("=" * 60)

    if not plan["files"]:
        print("\nNo file changes were proposed.")
        return {"applied": 0, "rejected": 0, "skipped": 0}

    print(f"\nFiles to generate live: {len(plan['files'])}")
    applied = 0
    rejected = 0
    skipped = 0

    for index, change in enumerate(plan["files"], start=1):
        path = change["path"]
        if is_protected_path(path, protected_paths):
            print(f"Blocked: {path} is protected by your original instruction.")
            skipped += 1
            continue

        try:
            action = file_manager.get_write_action(path)
            if action != change["action"]:
                print(
                    f"Reconciling file state: {change['action'].upper()} "
                    f"-> {action.upper()}"
                )
            validation = file_manager.validate_write(path, action)
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"Cannot prepare {path}: {exc}")
            skipped += 1
            continue

        print("\n" + "=" * 60)
        print(f"LIVE FILE {index} OF {len(plan['files'])}")
        print("=" * 60)
        print(f"Action: {action.upper()}")
        print(f"File: {path}")
        if change.get("reason"):
            print(f"Reason: {change['reason']}")
        if action == "replace":
            print("The existing file will be backed up before it is saved.")
            print("Save any unsaved edits in this VS Code tab before continuing.")

        if not confirm(f"Start live generation for {path}?"):
            print("File generation rejected.")
            rejected += 1
            continue

        try:
            file_manager.last_backup = None
            if action == "create":
                file_manager.create_empty_file(path)
            else:
                file_manager.backup_file(path)

            fragments = []
            change_request = {
                "path": path,
                "action": action,
                "reason": change.get("reason", ""),
            }

            # Validate a small live-stream prefix before opening or clearing the
            # editor. If the model starts in the wrong language, retry without
            # exposing that response to the user's workspace.
            stream = None
            prefix = []
            last_error = None
            for generation_attempt in range(1, 4):
                request_prompt = instruction
                if generation_attempt > 1:
                    request_prompt += (
                        "\n\nMANDATORY REGENERATION: Your previous response began "
                        f"with invalid source for {path}: {last_error}. "
                        "Start immediately with valid source code for the target "
                        "file's language. Do not output Python unless the target "
                        "extension is .py. Do not output plans or explanations."
                    )
                    print(
                        f"\nRetrying source generation "
                        f"({generation_attempt}/3)..."
                    )

                candidate = iter(strip_markdown_fences(
                    unwrap_serialized_source(
                        normalize_escaped_newlines(
                            ai.stream_file_content(
                                request_prompt, project_context, change_request,
                                retry=(generation_attempt > 1),
                            )
                        )
                    )
                ))
                candidate_prefix = []
                candidate_text = ""
                try:
                    while len(candidate_text) < 512 and "\n" not in candidate_text:
                        fragment = next(candidate)
                        candidate_prefix.append(fragment)
                        candidate_text += fragment
                    ai._validate_stream_prefix(path, candidate_text)
                    stream = candidate
                    prefix = candidate_prefix
                    break
                except StopIteration:
                    if candidate_text.strip():
                        try:
                            ai._validate_stream_prefix(path, candidate_text)
                            stream = iter(())
                            prefix = candidate_prefix
                            break
                        except ValueError as exc:
                            last_error = str(exc)
                    else:
                        last_error = "The model returned no usable source prefix."
                except ValueError as exc:
                    last_error = str(exc)

            if stream is None:
                raise RuntimeError(
                    f"Could not generate valid {Path(path).suffix} source after "
                    f"3 attempts. Last error: {last_error}"
                )

            computer.prepare_file_for_stream(
                path,
                exists=True,
                workspace=file_manager.get_workspace(),
            )

            def capture_stream():
                pending = "".join(prefix)
                for fragment in prefix:
                    fragments.append(fragment)
                    yield fragment
                for fragment in stream:
                    pending += fragment
                    ai._validate_stream_prefix(path, pending)
                    fragments.append(fragment)
                    yield fragment

            print("\nStreaming source code into VS Code. Keep the editor focused.")
            computer.type_code_stream(capture_stream())
            streamed_content = "".join(fragments)
            content = streamed_content

            if not content.strip() and Path(path).name != "__init__.py":
                raise RuntimeError("The AI generated an empty file.")
            if content.lstrip().startswith("```") or content.rstrip().endswith("```"):
                raise RuntimeError(
                    "The AI returned Markdown fences instead of source code. "
                    "The streamed editor contents were left unsaved."
                )

            ai._validate_generated_content(path, content)

            # VS Code is the sole writer after live typing. Verify its saved
            # contents instead of replacing the file behind the editor buffer.
            saved_path = save_streamed_editor_file(
                computer,
                file_manager,
                validation["path"],
                content,
            )
            print(f"\nSaved successfully: {saved_path}")
            if action == "replace" and file_manager.last_backup:
                print(f"Previous version backed up to: {file_manager.last_backup}")
            applied += 1

        except (ValueError, OSError, RuntimeError) as exc:
            if action == "create":
                try:
                    file_manager.remove_empty_file(path)
                except (ValueError, OSError, RuntimeError):
                    pass
            print(f"\nCould not complete live generation for {path}: {exc}")
            print(
                "Any partially typed code is still unsaved in VS Code. "
                "Review it and discard the unsaved editor contents if needed."
            )
            skipped += 1

    return {"applied": applied, "rejected": rejected, "skipped": skipped}


def run_development_agent(ai, inspector, file_manager, terminal, computer, instruction):
    if inspector.get_workspace() is None:
        print("Select a workspace first.")
        return

    protected_paths = extract_protected_paths(instruction)
    if protected_paths:
        print("\nProtected files from your request: " + ", ".join(sorted(protected_paths)))

    application = stream_and_apply_plan(
        ai,
        inspector,
        file_manager,
        computer,
        instruction,
        protected_paths,
    )
    print("\nDEVELOPMENT SUMMARY")
    print("-" * 60)
    print(f"Applied:  {application['applied']}")
    print(f"Rejected: {application['rejected']}")
    print(f"Skipped:  {application['skipped']}")
    print("-" * 60)

    if application["applied"] == 0:
        print("No changes were applied. Verification was not started.")
        return

    print("\nChanges have been saved. They have not yet been verified.")
    checks = terminal.suggest_checks()
    if not checks:
        print("\nNo automated checks were detected.")
        return

    results = run_checks(terminal, checks)
    for result in results:
        if result["success"] or result["skipped"]:
            continue

        failed_check = result
        repaired = False
        for attempt in range(1, MAX_REPAIR_ATTEMPTS + 1):
            print("\n" + "=" * 60)
            print(f"AUTOMATED REPAIR ATTEMPT {attempt}")
            print("=" * 60)
            try:
                repair_application = repair_failed_check(
                    ai, inspector, file_manager, computer, failed_check, attempt,
                    instruction, protected_paths
                )
            except (ValueError, RuntimeError, OSError) as exc:
                print(f"AI repair could not be generated: {exc}")
                break

            if repair_application["applied"] == 0:
                print("No repair changes were applied.")
                break

            print("\nRe-running the failed verification...")
            retry_result = terminal.run(failed_check["check"]["command"])
            print("\nRE-VERIFICATION RESULT")
            print("-" * 60)
            print(retry_result["output"])
            print("-" * 60)
            if retry_result["success"]:
                print(f"{failed_check['check']['name']}: PASSED AFTER REPAIR")
                repaired = True
                break

            print(f"{failed_check['check']['name']} is still failing.")
            failed_check = {"check": failed_check["check"], "output": retry_result["output"]}

        if not repaired:
            print("\nAutomatic repair did not resolve this check. Manual investigation may be required.")

    print("\nFINAL DEVELOPMENT REPORT")
    print("=" * 60)
    final_results = run_checks(
        terminal,
        [check["check"] for check in results if not check["skipped"]]
    ) if confirm("Run the original verification checks one final time?") else []

    if final_results:
        passed = sum(1 for result in final_results if result["success"])
        print(f"\nFinal checks passed: {passed}/{len(final_results)}")
    print("\nDevelopment session completed. Review the verification results above.")


def main():
    computer = Computer()
    inspector = ProjectInspector()
    file_manager = FileManager()
    terminal = TerminalManager()
    ai = None

    print("\nMYDEV AI — Local Software Development Agent")
    print("AI Runtime: Ollama")
    print(HELP)

    while True:
        try:
            raw = input("\nmydev> ").strip()
            if not raw:
                continue
            command, _, argument = raw.partition(" ")
            command = command.lower()
            argument = argument.strip()

            if command in {"quit", "exit"}:
                print("MyDev AI stopped.")
                break
            elif command == "help":
                print(HELP)

            elif command == "workspace":
                if not argument:
                    print('Usage: workspace "C:\\path\\to\\project"')
                    continue
                path = argument.strip('"').strip("'")
                workspace = inspector.set_workspace(path)
                file_manager.set_workspace(workspace)
                terminal.set_workspace(workspace)
                print(f"\nWorkspace selected: {workspace}")

            elif command == "inspect":
                if inspector.get_workspace() is None:
                    print("Select a workspace first.")
                    continue
                print("\nInspecting project...")
                print(inspector.inspect())
                print("\nProject inspection completed.")

            elif command == "files":
                if file_manager.get_workspace() is None:
                    print("Select a workspace first.")
                    continue
                files = file_manager.list_files()
                if not files:
                    print("No supported project files found.")
                    continue
                print("\nPROJECT FILES:")
                for file_path in files:
                    print(f"  {file_path}")
                print(f"\nTotal: {len(files)} files")

            elif command == "read":
                if not argument:
                    print("Usage: read <relative-file-path>")
                    continue
                path = argument.strip('"').strip("'")
                content = file_manager.read_file(path)
                print(f"\n--- {path} ---")
                print(content)
                print(f"\n--- END {path} ---")

            elif command == "write-live":
                if not argument:
                    print("Usage: write-live <relative-file-path>")
                    continue
                if file_manager.get_workspace() is None:
                    print("Select a workspace first.")
                    continue

                path = argument.strip('"').strip("'")
                try:
                    action = file_manager.get_write_action(path)
                    file_manager.validate_write(path, action)
                except (ValueError, OSError, RuntimeError) as exc:
                    print(f"Cannot prepare target: {exc}")
                    continue

                print(f"\\nTarget file: {path}")
                print(f"Action: {action.upper()}")
                content = read_multiline(
                    "Paste complete source code below (END alone finishes input)."
                )
                if content is None:
                    continue
                if not content.strip():
                    print("No source code supplied. Nothing was changed.")
                    continue
                if len(content.encode("utf-8")) > file_manager.max_write_bytes:
                    print(
                        "Source exceeds the safe file-size limit "
                        f"({file_manager.max_write_bytes} bytes). Nothing was changed."
                    )
                    continue
                if action == "replace":
                    print("The existing file will be backed up before VS Code is cleared.")
                if not confirm(f"Type the supplied code into VS Code and save {path}?"):
                    print("Live write cancelled.")
                    continue

                try:
                    result = write_ready_code_live(file_manager, computer, path, content)
                    print(f"\\nSaved and verified exactly: {result['path']}")
                    if result["backup"]:
                        print(f"Previous version backed up to: {result['backup']}")
                except (ValueError, OSError, RuntimeError) as exc:
                    print(f"\\nLive write failed: {exc}")
                    print(
                        "Check the VS Code tab before continuing. "
                        "Partially typed text may still be in the editor."
                    )

            elif command == "write":
                if not argument:
                    print("Usage: write <relative-file-path>")
                    continue
                path = argument.strip('"').strip("'")
                content = read_multiline(f"Enter content for {path}.")
                if content is None:
                    continue
                print(f"\nTarget file: {path}")
                print(f"Content length: {len(content)} characters")
                if not confirm("Save this content?"):
                    print("File operation cancelled.")
                    continue
                allow_overwrite = confirm("Allow replacing this file if it exists?")
                saved_path = file_manager.write_file(
                    path, content, allow_overwrite=allow_overwrite
                )
                print(f"\nFile saved successfully: {saved_path}")
                if file_manager.last_backup:
                    print(f"Backup created: {file_manager.last_backup}")

            elif command == "ask":
                if not argument:
                    print("Usage: ask <your development instruction>")
                    continue
                if ai is None:
                    ai = AIEngine()
                project_context = None
                if inspector.get_workspace() is not None:
                    print("Loading project context...")
                    project_context = inspector.get_relevant_context(
                        argument,
                        refresh_index=True,
                    )
                print("\nMyDev AI is thinking...\n")
                answer = ai.ask(argument, project_context)
                print("\nMYDEV AI")
                print("-" * 60)
                print(answer)
                print("-" * 60)

            elif command == "develop":
                if not argument:
                    print("Usage: develop <development request>")
                    continue
                if ai is None:
                    ai = AIEngine()
                run_development_agent(ai, inspector, file_manager, terminal, computer, argument)

            elif command == "reset":
                if ai is not None:
                    ai.reset_conversation()
                print("AI conversation history cleared.")

            elif command == "model":
                if ai is None:
                    ai = AIEngine()
                print(f"Local model: {ai.get_model()}")
                print(f"Ollama host: {ai.get_host()}")

            elif command == "test":
                if ai is None:
                    ai = AIEngine()
                success, message = ai.test_connection()
                print(message)
                if success:
                    print("MyDev AI is ready.")

            elif command == "run":
                if not argument:
                    print("Usage: run <command>")
                    continue
                if terminal.workspace is None:
                    print("Select a workspace first.")
                    continue
                print("\nYou are about to execute:")
                print(argument)
                print(f"\nWorking directory: {terminal.workspace}")
                if not confirm("Execute this command?"):
                    print("Command cancelled.")
                    continue
                result = terminal.run(argument)
                print("\nCOMMAND RESULT")
                print("-" * 60)
                print(result["output"])
                print("-" * 60)
                if result["success"]:
                    print("Exit code: 0 — SUCCESS")
                else:
                    print(f"Exit code: {result['return_code']} — FAILED")

            elif command == "code":
                code = read_multiline("Enter code for the VS Code editor.")
                if code and code.strip():
                    computer.type_code(code)

            elif command in {"type", "keys"}:
                if argument:
                    computer.type_code(argument)
                else:
                    print(f"Usage: {command} <code>")

            elif command == "focus":
                if computer.focus_vscode():
                    print("VS Code editor focused.")

            elif command == "press":
                if argument:
                    computer.press(argument)

            elif command == "hotkey":
                keys = [part.strip().lower() for part in argument.split("+") if part.strip()]
                if keys:
                    computer.hotkey(*keys)

            elif command == "wait":
                computer.wait(float(argument) if argument else 1.0)

            elif command == "screenshot":
                print(f"Saved: {computer.screenshot()}")

            else:
                print("Unknown command. Type 'help'.")

        except pyautogui.FailSafeException:
            print("\nEmergency stop triggered.")
            break
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"\nError: {exc}")
        except KeyboardInterrupt:
            print("\nStopped by user.")
            break


if __name__ == "__main__":
    main()
