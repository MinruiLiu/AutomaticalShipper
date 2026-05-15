from __future__ import annotations

from typing import Optional

from PyQt6.QtWidgets import (
  QComboBox,
  QDialog,
  QDialogButtonBox,
  QLabel,
  QVBoxLayout,
  QWidget,
)

from window.manager import WindowManager
from window.models import WindowInfo


def pick_window_dialog(
  parent: QWidget,
  window_manager: WindowManager,
  title: str = "选择窗口",
) -> Optional[WindowInfo]:
  wins = window_manager.list_windows()
  if not wins:
    return None
  dlg = QDialog(parent)
  dlg.setWindowTitle(title)
  lay = QVBoxLayout(dlg)
  lay.addWidget(QLabel("选择窗口（可先打开对应页面再选）："))
  combo = QComboBox()
  for w in wins:
    combo.addItem(f"{w.title}  [{w.width}×{w.height}]", w.id)
  lay.addWidget(combo)
  btns = QDialogButtonBox(
    QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
  )
  btns.accepted.connect(dlg.accept)
  btns.rejected.connect(dlg.reject)
  lay.addWidget(btns)
  if dlg.exec() != QDialog.DialogCode.Accepted:
    return None
  wid = combo.currentData()
  return window_manager.find_by_id(str(wid)) if wid else None
