# MyDev AI — Windows desktop coding agent (starter)

This is the first working foundation: a Python controller that sends keyboard
input to the application you have focused, such as the VS Code editor, and can
capture the screen.

## 1. Requirements

- Windows 10/11
- Python 3.10+
- Visual Studio Code

## 2. Setup

Open this folder in VS Code, then open its integrated terminal:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, run this for the current terminal only:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## 3. Run

```powershell
python -m mydev.main
```

Click inside a VS Code source editor so it has focus, then try:

```text
mydev> type print("Hello from MyDev AI")
mydev> hotkey ctrl+s
mydev> screenshot
```

The `type` command uses the clipboard and sends Ctrl+V, which is reliable for
multi-line source code. `keys` sends individual key events and is intended for
short plain text.

## Emergency stop

Move the mouse to the top-left corner of the screen. PyAutoGUI's failsafe
will stop the controller. You can also press Ctrl+C in the terminal.

## Current scope

This starter intentionally does not yet make autonomous coding decisions,
click arbitrary screen coordinates, or execute terminal commands. Those are
the next layers: screen understanding, AI task planning, controlled VS Code
editing, and build/test feedback.
