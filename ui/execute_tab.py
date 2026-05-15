from __future__ import annotations

import time
import traceback
from typing import Callable, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
  QApplication,
  QComboBox,
  QFormLayout,
  QGroupBox,
  QHBoxLayout,
  QLabel,
  QLineEdit,
  QListWidget,
  QListWidgetItem,
  QMessageBox,
  QPlainTextEdit,
  QPushButton,
  QSplitter,
  QTextEdit,
  QVBoxLayout,
  QWidget,
)

from capture import screen as capture_screen_mod
from capture.screen import capture_window_region, image_mean_brightness
from config import app_data_dir
from automation.focus import focus_window
from db.store import CustomerStore
from ocr.engine import OcrEngine
from parser.extract import ParsedFields
from ui.info_banner import InfoBanner
from ui.region_selector import RegionSelectorOverlay
from ui.window_picker import pick_window_dialog
from workflow.executor import WorkflowExecutor
from workflow.models import Workflow
from workflow.store import WorkflowStore
from window.manager import WindowManager


class _RunThread(QThread):
  log_line = pyqtSignal(str)
  finished_ok = pyqtSignal(bool, str, object)

  def __init__(
    self,
    executor: WorkflowExecutor,
    workflow: Workflow,
    stop_flag: Callable[[], bool],
  ) -> None:
    super().__init__()
    self._executor = executor
    self._workflow = workflow
    self._stop_flag = stop_flag

  def run(self) -> None:
    try:
      result = self._executor.run(
        self._workflow,
        log=lambda m: self.log_line.emit(m),
        should_stop=self._stop_flag,
      )
      self.finished_ok.emit(result.success, result.message, result.context.vars)
    except Exception as exc:
      self.log_line.emit(traceback.format_exc())
      self.finished_ok.emit(False, str(exc), {})


class ExecuteTab(QWidget):
  """执行已录制的流程，查看识别结果与日志。"""

  def __init__(
    self,
    window_manager: WindowManager,
    customer_store: CustomerStore,
    parent: Optional[QWidget] = None,
  ) -> None:
    super().__init__(parent)
    self._wm = window_manager
    self._db = customer_store
    self._store = WorkflowStore()
    self._ocr: Optional[OcrEngine] = None
    self._run_thread: Optional[_RunThread] = None
    self._stop_requested = False

    self._build_ui()
    self.reload_workflows()

  def _build_ui(self) -> None:
    root = QVBoxLayout(self)
    root.addWidget(
      InfoBanner(
        "执行流程",
        "1. 在下拉框选择已保存的流程（在「管理流程」里录制）\n"
        "2. 打开淘宝/发货平台窗口后，点击「开始执行」\n"
        "3. 或先用「测试 OCR」：选窗口 → 自动置顶 → 框选区域 → 立即识别\n\n"
        "提示：首次 OCR 较慢；macOS 需授予屏幕录制与辅助功能权限。",
        accent="#16a34a",
      )
    )

    run_box = QGroupBox("运行")
    run_lay = QHBoxLayout(run_box)
    self._workflow_combo = QComboBox()
    self._workflow_combo.setMinimumWidth(280)
    self._btn_refresh = QPushButton("刷新流程列表")
    self._btn_refresh.clicked.connect(self.reload_workflows)
    self._btn_run = QPushButton("▶  开始执行")
    self._btn_run.setStyleSheet(
      "QPushButton { background: #16a34a; color: white; font-weight: bold;"
      " min-height: 40px; font-size: 14px; padding: 8px 20px; border-radius: 8px; }"
    )
    self._btn_run.clicked.connect(self._run_workflow)
    self._btn_stop = QPushButton("■  停止")
    self._btn_stop.setEnabled(False)
    self._btn_stop.clicked.connect(self._stop_workflow)
    run_lay.addWidget(QLabel("选择流程"))
    run_lay.addWidget(self._workflow_combo, 1)
    run_lay.addWidget(self._btn_refresh)
    run_lay.addWidget(self._btn_run)
    run_lay.addWidget(self._btn_stop)
    root.addWidget(run_box)

    ocr_box = QGroupBox("测试 OCR（不跑完整流程）")
    ocr_lay = QHBoxLayout(ocr_box)
    self._btn_test_ocr = QPushButton("选窗口 → 框选区域 → 识别")
    self._btn_test_ocr.setToolTip("选择 App 并置顶后框选，立刻测试截图与 OCR")
    self._btn_test_ocr.clicked.connect(self._test_ocr_capture)
    ocr_lay.addWidget(self._btn_test_ocr)
    ocr_lay.addStretch()
    root.addWidget(ocr_box)

    self._status = QLabel("就绪 — 请选择一个流程后点击「开始执行」")
    self._status.setWordWrap(True)
    self._status.setStyleSheet("color: #475569; font-size: 13px; padding: 4px;")
    root.addWidget(self._status)

    splitter = QSplitter(Qt.Orientation.Horizontal)

    log_w = QWidget()
    log_lay = QVBoxLayout(log_w)
    log_lay.addWidget(QLabel("运行日志"))
    self._log = QPlainTextEdit()
    self._log.setReadOnly(True)
    self._log.setPlaceholderText("执行时这里会显示每一步在做什么…")
    log_lay.addWidget(self._log)
    splitter.addWidget(log_w)

    result_w = QWidget()
    res_lay = QVBoxLayout(result_w)
    res_lay.addWidget(QLabel("识别 / 流程结果（可复制）"))
    form = QFormLayout()
    self._field_name = QLineEdit()
    self._field_phone = QLineEdit()
    self._field_id = QLineEdit()
    self._field_province = QLineEdit()
    self._field_city = QLineEdit()
    self._field_district = QLineEdit()
    self._field_address_detail = QTextEdit()
    self._field_address_detail.setMaximumHeight(56)
    for w in (
      self._field_name,
      self._field_phone,
      self._field_id,
      self._field_province,
      self._field_city,
      self._field_district,
    ):
      w.setReadOnly(True)
    form.addRow("姓名", self._field_name)
    form.addRow("手机", self._field_phone)
    form.addRow("身份证", self._field_id)
    form.addRow("省份", self._field_province)
    form.addRow("城市", self._field_city)
    form.addRow("区/县", self._field_district)
    form.addRow("详细地址", self._field_address_detail)
    res_lay.addLayout(form)
    copy_row = QHBoxLayout()
    btn_copy_phone = QPushButton("复制手机")
    btn_copy_phone.clicked.connect(lambda: self._copy(self._field_phone.text()))
    btn_copy_all = QPushButton("复制全部")
    btn_copy_all.clicked.connect(self._copy_all)
    copy_row.addWidget(btn_copy_phone)
    copy_row.addWidget(btn_copy_all)
    res_lay.addLayout(copy_row)
    res_lay.addWidget(QLabel("历史客户（点击填入）"))
    self._history = QListWidget()
    self._history.itemClicked.connect(self._on_history)
    res_lay.addWidget(self._history)
    splitter.addWidget(result_w)
    splitter.setSizes([480, 420])
    root.addWidget(splitter, 1)

    self._reload_history()

  def reload_workflows(self) -> None:
    self._workflow_combo.blockSignals(True)
    self._workflow_combo.clear()
    workflows = self._store.list_all()
    for w in workflows:
      self._workflow_combo.addItem(f"{w.name}（{len(w.steps)} 步）", w.id)
    self._workflow_combo.blockSignals(False)
    if workflows:
      self._status.setText(f"已加载 {len(workflows)} 个流程，选择后点击「开始执行」")
    else:
      self._status.setText("还没有流程 — 请先到「管理流程」标签页录制并保存")

  def _current_workflow(self) -> Optional[Workflow]:
    wid = self._workflow_combo.currentData()
    if not wid:
      return None
    try:
      return self._store.load(str(wid))
    except FileNotFoundError:
      return None

  def _run_workflow(self) -> None:
    wf = self._current_workflow()
    if not wf or not wf.steps:
      QMessageBox.warning(
        self,
        "无法执行",
        "请先选择一个非空流程。\n\n在「管理流程」里添加节点并点「保存」。",
      )
      return
    if self._run_thread and self._run_thread.isRunning():
      return

    self._stop_requested = False
    self._btn_run.setEnabled(False)
    self._btn_stop.setEnabled(True)
    self._log.clear()
    self._log.appendPlainText(f"=== 开始：{wf.name} ===")
    self._status.setText("正在执行… 请勿操作鼠标键盘（除非流程需要）")

    if self._ocr is None:
      self._ocr = OcrEngine()
    executor = WorkflowExecutor(self._wm, self._db, self._ocr)
    self._run_thread = _RunThread(executor, wf, lambda: self._stop_requested)
    self._run_thread.log_line.connect(self._log.appendPlainText)
    self._run_thread.finished_ok.connect(self._on_finished)
    self._run_thread.start()

  def _stop_workflow(self) -> None:
    self._stop_requested = True
    self._status.setText("正在停止…")

  def _on_finished(self, ok: bool, message: str, vars_dict: object) -> None:
    self._btn_run.setEnabled(True)
    self._btn_stop.setEnabled(False)
    self._log.appendPlainText(f"=== {'完成' if ok else '失败'}: {message} ===")
    self._status.setText(message if ok else f"失败：{message}")
    if isinstance(vars_dict, dict):
      self._apply_vars_dict(vars_dict)
    self._reload_history()

  def _reload_history(self) -> None:
    self._history.clear()
    for rec in self._db.list_recent(30):
      self._history.addItem(
        QListWidgetItem(f"{rec.phone}  {rec.name or '-'}")
      )
      self._history.item(self._history.count() - 1).setData(
        Qt.ItemDataRole.UserRole, rec.phone
      )

  def _on_history(self, item: QListWidgetItem) -> None:
    phone = item.data(Qt.ItemDataRole.UserRole)
    rec = self._db.get_by_phone(phone) if phone else None
    if not rec:
      return
    self._field_name.setText(rec.name or "")
    self._field_phone.setText(rec.phone)
    self._field_id.setText(rec.id_number or "")
    self._field_province.setText(rec.province or "")
    self._field_city.setText(rec.city or "")
    self._field_district.setText(rec.district or "")
    self._field_address_detail.setPlainText(rec.address_detail or rec.address or "")

  def _copy(self, text: str) -> None:
    if text:
      QGuiApplication.clipboard().setText(text)
      self._status.setText("已复制到剪贴板")

  def _copy_all(self) -> None:
    parts = [
      f"姓名：{self._field_name.text()}",
      f"手机：{self._field_phone.text()}",
      f"身份证：{self._field_id.text()}",
      f"省份：{self._field_province.text()}",
      f"城市：{self._field_city.text()}",
      f"区/县：{self._field_district.text()}",
      f"详细地址：{self._field_address_detail.toPlainText()}",
    ]
    self._copy("\n".join(parts))

  def _apply_vars_dict(self, vars_dict: dict) -> None:
    self._field_name.setText(str(vars_dict.get("name") or ""))
    self._field_phone.setText(str(vars_dict.get("phone") or ""))
    self._field_id.setText(str(vars_dict.get("id_number") or ""))
    self._field_province.setText(str(vars_dict.get("province") or ""))
    self._field_city.setText(str(vars_dict.get("city") or ""))
    self._field_district.setText(str(vars_dict.get("district") or ""))
    detail = vars_dict.get("address_detail") or vars_dict.get("address") or ""
    self._field_address_detail.setPlainText(str(detail))

  def apply_parsed(self, parsed: ParsedFields) -> None:
    self._field_name.setText(parsed.name or "")
    self._field_phone.setText(parsed.phone or "")
    self._field_id.setText(parsed.id_number or "")
    self._field_province.setText(parsed.province or "")
    self._field_city.setText(parsed.city or "")
    self._field_district.setText(parsed.district or "")
    self._field_address_detail.setPlainText(parsed.address_detail or "")

  def _test_ocr_capture(self) -> None:
    win = pick_window_dialog(self, self._wm, "测试 OCR：选择窗口")
    if not win:
      return
    ok = QMessageBox.question(
      self,
      "测试 OCR",
      f"将把窗口置于最前：\n\n「{win.title}」\n\n"
      "亮色区域=该窗口，请框选要识别的文字区域。\n\n继续？",
      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    if ok != QMessageBox.StandardButton.Yes:
      return

    self.window().showMinimized()

    def on_cancel() -> None:
      self.window().showNormal()
      self.window().raise_()
      self._status.setText("已取消 OCR 测试")

    def on_region(left: int, top: int, width: int, height: int) -> None:
      self.window().showNormal()
      self.window().raise_()
      refreshed = self._wm.find_by_id(win.id) or win
      focus_window(refreshed)
      time.sleep(0.45)
      refreshed = self._wm.find_by_id(win.id) or refreshed
      self._status.setText("OCR 识别中…（首次加载模型较慢）")
      self._log.appendPlainText(
        f"--- OCR 测试：{refreshed.title} 区域 ({left},{top}) {width}×{height} ---"
      )
      QApplication.processEvents()
      try:
        img = capture_window_region(
          refreshed, left, top, width, height
        )
        debug_dir = app_data_dir() / "debug"
        debug_dir.mkdir(parents=True, exist_ok=True)
        debug_path = debug_dir / "last_ocr.png"
        img.save(debug_path)
        bright = image_mean_brightness(img)
        method = capture_screen_mod.last_capture_method or "未知"
        self._log.appendPlainText(
          f"截图: {img.size[0]}×{img.size[1]} px 亮度={bright:.0f} 方式={method}  预览: {debug_path}"
        )
        if bright < 15:
          raise RuntimeError(
            f"截图几乎全黑，请授予屏幕录制权限并确认目标窗口可见。预览: {debug_path}"
          )
        if self._ocr is None:
          self._ocr = OcrEngine()
        text = self._ocr.recognize(img)
        from parser.extract import parse_text
        from workflow.executor import WorkflowExecutor

        parsed = parse_text(text)
        self.apply_parsed(parsed)
        WorkflowExecutor._log_ocr_result(self._log.appendPlainText, text, parsed)
        self._status.setText("OCR 测试完成 — 详见左侧运行日志")
      except Exception as exc:
        self._log.appendPlainText(traceback.format_exc())
        QMessageBox.critical(self, "OCR 失败", str(exc))
        self._status.setText(f"OCR 失败: {exc}")

    overlay = RegionSelectorOverlay.start_for_window(
      win,
      self._wm,
      on_confirmed=on_region,
      on_cancelled=on_cancel,
    )
    overlay.destroyed.connect(lambda: self.window().showNormal())
