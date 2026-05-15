from __future__ import annotations

import platform
from typing import Optional, Tuple

import mss
from PIL import Image

from window.models import WindowInfo

# 上次截图使用的方法（写入 debug 日志）
last_capture_method: str = ""


def _scale_factor() -> float:
  try:
    from PyQt6.QtGui import QGuiApplication

    app = QGuiApplication.instance()
    if app is not None:
      screen = app.primaryScreen()
      if screen is not None:
        return float(screen.devicePixelRatio())
  except Exception:
    pass
  return 1.0


def _grab_mss(left: int, top: int, width: int, height: int) -> Image.Image:
  with mss.mss() as sct:
    shot = sct.grab({"left": int(left), "top": int(top), "width": int(width), "height": int(height)})
  return Image.frombytes("RGB", shot.size, shot.rgb)


def image_mean_brightness(img: Image.Image) -> float:
  import numpy as np

  arr = np.array(img.convert("RGB"))
  if arr.size == 0:
    return 0.0
  return float(arr.mean())


def capture_screen_region(
  left: int, top: int, width: int, height: int, scale: Optional[float] = None
) -> Image.Image:
  global last_capture_method
  if width <= 0 or height <= 0:
    raise ValueError("Capture region must have positive width and height")

  if platform.system() == "Darwin":
    try:
      from capture.darwin_capture import capture_screen_region_screencapture

      img = capture_screen_region_screencapture(left, top, width, height)
      if image_mean_brightness(img) >= 15:
        last_capture_method = "macOS screencapture"
        return img
    except Exception:
      pass

  sf = scale if scale is not None else _scale_factor()
  img_scaled = _grab_mss(
    int(left * sf), int(top * sf), int(width * sf), int(height * sf)
  )

  if sf > 1.01 and image_mean_brightness(img_scaled) < 18:
    img_logical = _grab_mss(left, top, width, height)
    if image_mean_brightness(img_logical) > image_mean_brightness(img_scaled):
      last_capture_method = "mss (logical fallback)"
      return img_logical

  last_capture_method = "mss"
  return img_scaled


def capture_window_region(
  window: WindowInfo,
  rel_left: int,
  rel_top: int,
  rel_width: int,
  rel_height: int,
  scale: Optional[float] = None,
) -> Image.Image:
  """截取窗口内区域。macOS 优先用 Quartz 按窗口截图（避免 mss 黑屏）。"""
  global last_capture_method

  if platform.system() == "Darwin":
    try:
      from capture.darwin_capture import capture_window_region_quartz

      img = capture_window_region_quartz(
        window, rel_left, rel_top, rel_width, rel_height
      )
      if image_mean_brightness(img) >= 15:
        last_capture_method = "macOS Quartz 窗口截图"
        return img
    except Exception:
      pass

  abs_left = window.left + rel_left
  abs_top = window.top + rel_top
  img = capture_screen_region(abs_left, abs_top, rel_width, rel_height, scale)
  if last_capture_method.startswith("macOS"):
    last_capture_method += " + 屏幕区域回退"
  return img


def image_to_png_bytes(img: Image.Image) -> bytes:
  from io import BytesIO

  buf = BytesIO()
  img.save(buf, format="PNG")
  return buf.getvalue()


def region_tuple(
  rel_left: int, rel_top: int, rel_width: int, rel_height: int
) -> Tuple[int, int, int, int]:
  return rel_left, rel_top, rel_width, rel_height
