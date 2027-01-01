# MyDev AI

MyDev AI is a Windows desktop coding assistant powered by a local Ollama model. It inspects a selected project, answers questions using relevant source files, proposes complete file changes, and can run user-approved verification commands.

## Features

- **Local AI runtime:** connects to Ollama; the default model is `qwen2.5-coder:3b`.
- **Project inspection:** detects common technologies and indexes source files, declarations, and imports.
- **Relevant source context:** selects files related to the current request and supplies their actual contents to the model, rather than relying only on a project file index.
- **Controlled file changes:** produces complete-file proposals, validates paths and Python syntax, asks before applying changes, and backs up replaced files.
- **Verification workflow:** suggests project checks and asks before running each command. Failed checks can be sent back to the model for a proposed repair.
- **Desktop typing:** can type multiline code into the focused VS Code editor using the configured natural typing delays.
- **Workspace protections:** excludes common build/dependency folders and secret files from project context and blocks unsafe write paths.

## Requirements

- Windows 10 or 11
- Python 3.10+
- Visual Studio Code
- Ollama installed and running
- A coding model available locally (default: `qwen2.5-coder:3b`)

## Setup

Open the project folder in PowerShell:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, allow it for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

Pull the default model if it is not already installed:

```powershell
ollama pull qwen2.5-coder:3b
```

Optional configuration can be placed in a local `.env` file:

```dotenv
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=qwen2.5-coder:3b
OLLAMA_TIMEOUT=600
```

Do not commit `.env` or put credentials in project files.

## Start MyDev AI

```powershell
python -m mydev.main
```

Select a project workspace before asking project-specific questions:

```text
mydev> workspace "C:\\path\\to\\your\\project"
mydev> inspect
mydev> ask explain how authentication works
mydev> develop add input validation to the registration form
```

The `develop` workflow analyses relevant project files, asks the model for a file plan, and then streams each approved file's source directly from Ollama into the VS Code editor. You can watch the code appear progressively at the existing slow typing pace. MyDev AI does not generate the complete source file first and paste it afterward.

Each file requires approval before typing begins. Existing files are backed up under `.mydev_backups/` before they are replaced. New files are created as empty, approved workspace placeholders before VS Code opens their exact absolute paths through the `code` command-line launcher. The validated streamed contents then replace those placeholders; generation no longer depends on an untitled editor or Save As dialog. Generated Python is checked for syntax, tab indentation, and four-space indentation before it is saved. Generation instructions also require indentation to follow actual block nesting rather than accumulate from one line to the next. If generation or validation fails, any partial editor contents are left unsaved for review. Automatic repair uses the same live-streaming workflow. After changes are applied, MyDev AI offers detected tests/build checks and asks before executing them.

Keep VS Code open with the selected project loaded, and ensure the VS Code `code` command is available on PATH so MyDev can open the exact approved file rather than relying on fuzzy Quick Open selection. For an existing file, save any unsaved editor changes before approving replacement. Keep the target editor visible while MyDev AI types; the configured character, punctuation, symbol, whitespace, and line delays are unchanged.

## Desktop typing

Click the intended VS Code editor before using the desktop typing commands:

```text
mydev> focus
mydev> code
mydev> type print("Hello from MyDev AI")
mydev> screenshot
```

For multiline input, enter `END` alone on a line to finish. The typing delays in `mydev/computer.py` are intentionally slow and are configurable in code; MyDev AI does not silently speed up typing. Review the focused editor and target file before sending code because desktop typing acts on the currently focused application.

## Terminal and safety

- The `run` command always displays the command and workspace and asks for confirmation.
- Suggested tests and build commands also require individual approval.
- Commands run with the selected workspace as their working directory and have a timeout.
- Review commands carefully before approving them. A command launched by the terminal can still modify files, access the network, or affect software installed on the machine.
- AI-generated changes are proposals, not trusted instructions. Review the full proposed content before approving.
- Keep backups and use Git so changes can be reviewed or reverted.

## Tests

Run the automated test suite from the repository root:

```powershell
python -m unittest discover -v
```

## Current limitations

- Ollama runs locally; model quality and response time depend on the installed model and hardware.
- Project context is relevance-ranked and bounded by a character budget. Very large projects may require narrower requests.
- Automated checks are inferred from common project files and are not a substitute for reviewing the application.
- Desktop typing depends on VS Code being available and the intended editor having focus.
