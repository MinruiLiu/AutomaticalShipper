from __future__ import annotations

import platform


def primary_screen_height() -> int:
  try:
    from PyQt6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is not None:
      screen = app.primaryScreen()
      if screen is not None:
        return int(screen.geometry().height())
  except Exception:
    pass
  return 1080


def menubar_height() -> int:
  """主屏菜单栏高度（逻辑像素），用于辅助校正。"""
  if platform.system() != "Darwin":
    return 0
  try:
    from AppKit import NSScreen

    sf = NSScreen.mainScreen().frame()
    vf = NSScreen.mainScreen().visibleFrame()
    return int((sf.origin.y + sf.size.height) - (vf.origin.y + vf.size.height))
  except Exception:
    pass
  try:
    from PyQt6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is not None:
      s = app.primaryScreen()
      if s is not None:
        g, a = s.geometry(), s.availableGeometry()
        return max(0, int(a.y() - g.y()))
  except Exception:
    pass
  return 0


def quartz_bounds_to_top_left(x: float, y: float, width: float, height: float) -> tuple[int, int, int, int]:
  """
  将 kCGWindowBounds 转为 Qt 全局坐标（左上角原点）。

  macOS 10.11+ 屏幕坐标原点在主屏左上角，Y 即为窗口顶边；
  旧逻辑按左下角翻转会导致高亮区域整体偏下（约一个菜单栏高度）。
  """
  xi, yi, wi, hi = int(x), int(y), int(width), int(height)

  if platform.system() != "Darwin":
    return xi, yi, wi, hi

  sh = primary_screen_height()

  # 现代 macOS：Y 为顶边（Apple 文档 screen space, origin upper-left）
  top = yi
  if top < -80 or top + hi > sh + 120:
    # 少数窗口仍呈 legacy 底边坐标，再尝试翻转
    top = int(sh - y - height)

  return xi, top, wi, hi


def bounds_plausible(left: int, top: int, width: int, height: int) -> bool:
  sh = primary_screen_height()
  if width <= 0 or height <= 0:
    return False
  if top < -50 or top > sh + 50:
    return False
  if top + height > sh + 80:
    return False
  return True
