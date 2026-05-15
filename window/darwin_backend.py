from __future__ import annotations

from typing import Any, List

from window.models import WindowInfo
from window.screen_coords import quartz_bounds_to_top_left

try:
  from Quartz import (
    CGWindowListCopyWindowInfo,
    kCGNullWindowID,
    kCGWindowListOptionOnScreenOnly,
  )
except ImportError as exc:  # pragma: no cover
  raise ImportError(
    "macOS backend requires pyobjc-framework-Quartz. "
    "Run: pip install pyobjc-framework-Quartz pyobjc-framework-Cocoa"
  ) from exc


def _bounds_dict(win: dict[str, Any]) -> dict[str, float]:
  bounds = win.get("kCGWindowBounds") or {}
  return {
    "left": float(bounds.get("X", 0)),
    "top": float(bounds.get("Y", 0)),
    "width": float(bounds.get("Width", 0)),
    "height": float(bounds.get("Height", 0)),
  }


class DarwinWindowBackend:
  def list_windows(self) -> List[WindowInfo]:
    raw = CGWindowListCopyWindowInfo(
      kCGWindowListOptionOnScreenOnly, kCGNullWindowID
    )
    result: List[WindowInfo] = []
    for win in raw:
      title = (win.get("kCGWindowName") or "").strip()
      owner = (win.get("kCGWindowOwnerName") or "").strip()
      if not title and not owner:
        continue
      display_title = title if title else owner
      if owner and title and owner not in title:
        display_title = f"{owner} — {title}"

      bounds = _bounds_dict(win)
      left, top, width, height = quartz_bounds_to_top_left(
        bounds["left"], bounds["top"], bounds["width"], bounds["height"]
      )
      if width <= 0 or height <= 0:
        continue

      window_id = str(win.get("kCGWindowNumber", display_title))
      result.append(
        WindowInfo(
          id=window_id,
          title=display_title,
          left=left,
          top=top,
          width=width,
          height=height,
          platform="Darwin",
          owner=owner,
        )
      )
    # Deduplicate by id (Quartz can return duplicates in edge cases)
    seen: set[str] = set()
    unique: List[WindowInfo] = []
    for w in result:
      if w.id in seen:
        continue
      seen.add(w.id)
      unique.append(w)
    unique.sort(key=lambda x: x.title.lower())
    return unique
