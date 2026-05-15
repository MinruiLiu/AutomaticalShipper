from __future__ import annotations

import platform
import time


def click_screen(x: int, y: int, button: str = "left") -> None:
  """
  点击屏幕逻辑坐标。
  与录制时 QCursor.pos() 一致；macOS 上 pyautogui 亦使用逻辑坐标，勿乘 Retina 倍率。
  """
  import pyautogui

  pyautogui.FAILSAFE = True
  pyautogui.click(int(x), int(y), button=button)


def paste_clipboard() -> None:
  import pyautogui

  pyautogui.FAILSAFE = True
  mod = "command" if platform.system() == "Darwin" else "ctrl"
  pyautogui.hotkey(mod, "v")
  time.sleep(0.15)


def type_text(text: str, interval: float = 0.02) -> None:
  import pyautogui

  pyautogui.FAILSAFE = True
  if not text:
    return
  if all(ord(c) < 128 for c in text):
    pyautogui.write(text, interval=interval)
  else:
    _type_unicode(text)


def _type_unicode(text: str) -> None:
  """中文等通过剪贴板粘贴输入。"""
  from PyQt6.QtGui import QGuiApplication

  clip = QGuiApplication.clipboard()
  old = clip.text()
  clip.setText(text)
  paste_clipboard()
  time.sleep(0.1)
  if old:
    clip.setText(old)
