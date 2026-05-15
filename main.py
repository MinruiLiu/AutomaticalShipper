#!/usr/bin/env python3
"""
Automatical Shipper — 本地桌面 OCR 助手（无外部 API）

用法:
  python main.py

macOS 首次运行可能需要在 系统设置 → 隐私与安全性 → 屏幕录制 / 辅助功能
中允许终端或 Python。
"""

from ui.main_window import run_app


if __name__ == "__main__":
  run_app()
