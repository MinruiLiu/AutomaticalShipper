from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap

_click_cursor: QCursor | None = None
_region_cursor: QCursor | None = None


def _cross_cursor(color: QColor, size: int = 32) -> QCursor:
  pix = QPixmap(size, size)
  pix.fill(Qt.GlobalColor.transparent)
  p = QPainter(pix)
  p.setRenderHint(QPainter.RenderHint.Antialiasing)
  pen = QPen(color, 2)
  p.setPen(pen)
  c = size // 2
  p.drawLine(c, 2, c, size - 2)
  p.drawLine(2, c, size - 2, c)
  p.setBrush(color)
  p.drawEllipse(c - 3, c - 3, 6, 6)
  p.end()
  return QCursor(pix, c, c)


def click_cursor() -> QCursor:
  """须在 QApplication 创建之后调用。"""
  global _click_cursor
  if _click_cursor is None:
    _click_cursor = _cross_cursor(QColor(255, 80, 80))
  return _click_cursor


def region_cursor() -> QCursor:
  """须在 QApplication 创建之后调用。"""
  global _region_cursor
  if _region_cursor is None:
    _region_cursor = _cross_cursor(QColor(0, 200, 120))
  return _region_cursor
