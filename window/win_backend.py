from __future__ import annotations

from typing import List

from window.models import WindowInfo

try:
  import pygetwindow as gw
except ImportError as exc:  # pragma: no cover
  raise ImportError("Windows backend requires pygetwindow") from exc


class WinWindowBackend:
  def list_windows(self) -> List[WindowInfo]:
    result: List[WindowInfo] = []
    for w in gw.getAllWindows():
      title = (w.title or "").strip()
      if not title:
        continue
      if w.width <= 0 or w.height <= 0:
        continue
      hwnd = getattr(w, "_hWnd", None)
      win_id = str(hwnd) if hwnd is not None else title
      result.append(
        WindowInfo(
          id=win_id,
          title=title,
          left=int(w.left),
          top=int(w.top),
          width=int(w.width),
          height=int(w.height),
          platform="Windows",
          owner="",
        )
      )
    result.sort(key=lambda x: x.title.lower())
    return result
