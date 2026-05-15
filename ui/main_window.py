from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication, QMainWindow, QStatusBar, QTabWidget

from config import app_data_dir
from db.store import CustomerStore
from ui.execute_tab import ExecuteTab
from ui.workflow_manage_tab import WorkflowManageTab
from window.manager import WindowManager


class MainWindow(QMainWindow):
  def __init__(self) -> None:
    super().__init__()
    self.setWindowTitle("Automatical Shipper — 本地发货助手")
    self.resize(1040, 800)

    self._wm = WindowManager()
    self._db = CustomerStore(app_data_dir() / "customers.db")

    tabs = QTabWidget()
    self._execute_tab = ExecuteTab(self._wm, self._db)
    self._manage_tab = WorkflowManageTab(self._wm, self._db)
    self._manage_tab.workflows_changed.connect(self._execute_tab.reload_workflows)

    tabs.addTab(self._execute_tab, "▶  执行")
    tabs.addTab(self._manage_tab, "⚙  管理流程")
    self.setCentralWidget(tabs)

    status = QStatusBar()
    status.showMessage(
      "执行：运行已保存流程  |  管理流程：录制步骤  |  "
      "数据目录: ~/.automatical_shipper/"
    )
    self.setStatusBar(status)


def run_app() -> None:
  app = QApplication(sys.argv)
  app.setApplicationName("Automatical Shipper")
  win = MainWindow()
  win.show()
  sys.exit(app.exec())
