from __future__ import annotations

from PyQt6.QtWidgets import QLabel, QWidget, QVBoxLayout


class InfoBanner(QWidget):
  def __init__(self, title: str, body: str, accent: str = "#0ea5e9", parent=None) -> None:
    super().__init__(parent)
    self.setStyleSheet(
      f"""
      InfoBanner {{
        background: #f0f9ff;
        border-left: 4px solid {accent};
        border-radius: 6px;
      }}
      """
    )
    lay = QVBoxLayout(self)
    lay.setContentsMargins(14, 10, 14, 10)
    t = QLabel(title)
    t.setStyleSheet("font-weight: bold; font-size: 14px; color: #0f172a;")
    b = QLabel(body)
    b.setWordWrap(True)
    b.setStyleSheet("font-size: 13px; color: #334155; line-height: 1.4;")
    lay.addWidget(t)
    lay.addWidget(b)
