from __future__ import annotations

import platform
import sys
from typing import List, Optional

from window.models import WindowInfo


class WindowManager:
  """Platform-specific window listing and lookup."""

  def __init__(self) -> None:
    self._system = platform.system()
    if self._system == "Windows":
      from window.win_backend import WinWindowBackend

      self._backend = WinWindowBackend()
    elif self._system == "Darwin":
      from window.darwin_backend import DarwinWindowBackend

      self._backend = DarwinWindowBackend()
    else:
      raise RuntimeError(
        f"Unsupported OS: {self._system}. MVP supports Windows and macOS only."
      )

  def list_windows(self) -> List[WindowInfo]:
    return self._backend.list_windows()

  def find_by_id(self, window_id: str) -> Optional[WindowInfo]:
    for win in self.list_windows():
      if win.id == window_id:
        return win
    return None

  def find_by_title_substring(self, needle: str) -> List[WindowInfo]:
    needle_lower = needle.lower()
    return [w for w in self.list_windows() if needle_lower in w.title.lower()]

  def windows_for_combo(self) -> List[WindowInfo]:
    return self.list_windows()
