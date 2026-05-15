from __future__ import annotations

import platform
import subprocess
from typing import Optional

from window.models import WindowInfo


def focus_window(win: WindowInfo) -> bool:
  system = platform.system()
  if system == "Windows":
    return _focus_windows(win)
  if system == "Darwin":
    return _focus_darwin(win)
  return False


def _focus_windows(win: WindowInfo) -> bool:
  try:
    import pygetwindow as gw
  except ImportError:
    return False

  try:
    hwnd = int(win.id)
    for w in gw.getAllWindows():
      if getattr(w, "_hWnd", None) == hwnd:
        w.activate()
        return True
  except ValueError:
    pass

  matches = [w for w in gw.getAllWindows() if (w.title or "") == win.title]
  if matches:
    matches[0].activate()
    return True
  return False


def _focus_darwin(win: WindowInfo) -> bool:
  owner = win.owner or _owner_from_title(win.title)
  if not owner:
    return False
  script = f'tell application "System Events" to tell process "{_escape(owner)}" to set frontmost to true'
  try:
    subprocess.run(
      ["osascript", "-e", script],
      check=True,
      capture_output=True,
      timeout=5,
    )
    return True
  except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
    return False


def _owner_from_title(title: str) -> Optional[str]:
  if " — " in title:
    return title.split(" — ", 1)[0].strip()
  return None


def _escape(s: str) -> str:
  return s.replace("\\", "\\\\").replace('"', '\\"')
