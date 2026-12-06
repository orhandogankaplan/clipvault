"""Double-click (or shortcut) entry point. Errors are shown in a dialog, never swallowed."""
import os
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = os.path.join(HERE, ".venv")
VENV_PYTHONW = os.path.join(VENV, "Scripts", "pythonw.exe")

# Opened with the system Python (e.g. a double-click on this file)? Re-launch with
# the project's own environment, where PySide6 is installed.
if os.path.exists(VENV_PYTHONW) and os.path.normcase(os.path.abspath(sys.prefix)) != os.path.normcase(VENV):
    subprocess.Popen([VENV_PYTHONW, os.path.abspath(__file__), *sys.argv[1:]], cwd=HERE)
    raise SystemExit(0)

sys.path.insert(0, HERE)

try:
    from clipvault.app import run
except Exception:  # e.g. PySide6 missing
    import ctypes
    msg = traceback.format_exc()
    ctypes.windll.user32.MessageBoxW(None, msg[-1500:] + "\n\nRun install.bat once to set ClipVault up.",
                                     "ClipVault could not start", 0x10)
    raise SystemExit(1)

raise SystemExit(run())
