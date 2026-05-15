from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class PickerConfirmBar(QWidget):
  """拾取完成后的确认条：确认 / 重选 / 取消。"""

  confirmed = pyqtSignal()
  retry = pyqtSignal()
  cancelled = pyqtSignal()

  def __init__(self, parent: Optional[QWidget] = None) -> None:
    super().__init__(parent)
    self.setWindowFlags(
      Qt.WindowType.FramelessWindowHint
      | Qt.WindowType.WindowStaysOnTopHint
      | Qt.WindowType.Tool,
    )
    self.setStyleSheet(
      """
      PickerConfirmBar {
        background: #1e293b;
        border: 2px solid #38bdf8;
        border-radius: 12px;
      }
      QLabel { color: #f8fafc; font-size: 14px; padding: 4px 8px; }
      QPushButton {
        min-width: 88px; min-height: 36px; font-size: 13px;
        border-radius: 8px; padding: 6px 14px;
      }
      QPushButton#ok { background: #16a34a; color: white; font-weight: bold; }
      QPushButton#retry { background: #475569; color: white; }
      QPushButton#cancel { background: #7f1d1d; color: white; }
      """
    )
    lay = QHBoxLayout(self)
    lay.setContentsMargins(16, 12, 16, 12)
    self._detail = QLabel("")
    lay.addWidget(self._detail, 1)
    btn_ok = QPushButton("✓ 确认")
    btn_ok.setObjectName("ok")
    btn_ok.clicked.connect(self.confirmed.emit)
    btn_retry = QPushButton("↺ 重选")
    btn_retry.setObjectName("retry")
    btn_retry.clicked.connect(self.retry.emit)
    btn_cancel = QPushButton("✕ 取消")
    btn_cancel.setObjectName("cancel")
    btn_cancel.clicked.connect(self.cancelled.emit)
    lay.addWidget(btn_ok)
    lay.addWidget(btn_retry)
    lay.addWidget(btn_cancel)

  def set_detail(self, text: str) -> None:
    self._detail.setText(text)
