from __future__ import annotations

import platform
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from window.models import WindowInfo


def capture_window_region_quartz(
  window: WindowInfo,
  rel_left: int,
  rel_top: int,
  rel_width: int,
  rel_height: int,
) -> Image.Image:
  """
  通过 CGWindowListCreateImage 截取指定窗口（不依赖 mss 屏幕录制）。
  返回区域为相对窗口左上角的逻辑坐标。
  """
  if platform.system() != "Darwin":
    raise RuntimeError("Quartz capture only on macOS")

  from Quartz import (
    CGDataProviderCopyData,
    CGImageGetBytesPerRow,
    CGImageGetDataProvider,
    CGImageGetHeight,
    CGImageGetWidth,
    CGWindowListCreateImage,
    CGRectNull,
    kCGWindowImageBoundsIgnoreFraming,
    kCGWindowListOptionIncludingWindow,
  )

  wid = int(window.id)
  cg_image = CGWindowListCreateImage(
    CGRectNull,
    kCGWindowListOptionIncludingWindow,
    wid,
    kCGWindowImageBoundsIgnoreFraming,
  )
  if cg_image is None:
    raise RuntimeError(f"无法截取窗口 id={wid}（可能被系统拒绝）")

  width = int(CGImageGetWidth(cg_image))
  height = int(CGImageGetHeight(cg_image))
  bytes_per_row = int(CGImageGetBytesPerRow(cg_image))
  data = CGDataProviderCopyData(CGImageGetDataProvider(cg_image))
  full = Image.frombuffer(
    "RGBA",
    (width, height),
    data,
    "raw",
    "BGRA",
    bytes_per_row,
    1,
  ).convert("RGB")

  # 截图像素常为 Retina 2x，相对 window 逻辑尺寸换算裁剪框
  scale_x = width / max(window.width, 1)
  scale_y = height / max(window.height, 1)

  x1 = int(rel_left * scale_x)
  y1 = int(rel_top * scale_y)
  x2 = int((rel_left + rel_width) * scale_x)
  y2 = int((rel_top + rel_height) * scale_y)
  x1 = max(0, min(x1, width - 1))
  y1 = max(0, min(y1, height - 1))
  x2 = max(x1 + 1, min(x2, width))
  y2 = max(y1 + 1, min(y2, height))

  return full.crop((x1, y1, x2, y2))


def capture_screen_region_screencapture(
  left: int, top: int, width: int, height: int,
) -> Image.Image:
  """macOS screencapture 命令（逻辑坐标）。"""
  if platform.system() != "Darwin":
    raise RuntimeError("screencapture only on macOS")

  with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
    path = tmp.name
  try:
    # -R x,y,w,h  左上角原点；-x 不播放快门声
    subprocess.run(
      ["screencapture", "-x", "-R", f"{left},{top},{width},{height}", path],
      check=True,
      capture_output=True,
      timeout=15,
    )
    return Image.open(path).convert("RGB")
  finally:
    Path(path).unlink(missing_ok=True)
