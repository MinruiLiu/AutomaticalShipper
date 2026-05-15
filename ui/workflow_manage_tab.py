from __future__ import annotations

from typing import List, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
  QAbstractItemView,
  QComboBox,
  QDialog,
  QDialogButtonBox,
  QFormLayout,
  QGroupBox,
  QHBoxLayout,
  QInputDialog,
  QLabel,
  QLineEdit,
  QListWidget,
  QListWidgetItem,
  QMessageBox,
  QPushButton,
  QVBoxLayout,
  QWidget,
)

from db.store import CustomerStore
from ui.click_record_overlay import ClickRecordOverlay
from ui.info_banner import InfoBanner
from ui.region_selector import RegionSelectorOverlay
from ui.window_picker import pick_window_dialog
from window.manager import WindowManager
from window.models import WindowInfo
from workflow.models import CONTEXT_FIELDS, StepKind, Workflow, WorkflowStep
from workflow.step_summary import summarize_step
from workflow.store import WorkflowStore


class WorkflowManageTab(QWidget):
  """录制、编辑、保存自动化流程（不在此页执行）。"""

  workflows_changed = pyqtSignal()

  def __init__(
    self,
    window_manager: WindowManager,
    customer_store: CustomerStore,
    parent: Optional[QWidget] = None,
  ) -> None:
    super().__init__(parent)
    self._wm = window_manager
    self._db = customer_store  # noqa: F841 — 预留
    self._store = WorkflowStore()
    self._workflow: Optional[Workflow] = None
    self._active_overlay: Optional[QWidget] = None

    self._build_ui()
    self._reload_workflow_list()

  def _build_ui(self) -> None:
    root = QVBoxLayout(self)
    root.addWidget(
      InfoBanner(
        "管理流程（录制）",
        "按你真实操作顺序添加节点，例如：\n"
        "切换窗口 → 录制点击「去发货」→ OCR 框选收货信息 → 切换发货平台 → 复制手机 → 粘贴\n\n"
        "录制点击/框选时：鼠标会变成彩色十字，完成后务必点底部「确认」。\n"
        "保存后请到「执行」标签页运行。",
        accent="#7c3aed",
      )
    )

    file_row = QHBoxLayout()
    self._workflow_combo = QComboBox()
    self._workflow_combo.setMinimumWidth(200)
    self._workflow_combo.currentIndexChanged.connect(self._on_workflow_selected)
    self._name_edit = QLineEdit()
    self._name_edit.setPlaceholderText("流程名称，如：淘宝跨境发货")
    file_row.addWidget(QLabel("当前流程"))
    file_row.addWidget(self._workflow_combo, 1)
    file_row.addWidget(self._name_edit, 1)
    self._btn_new = QPushButton("新建")
    self._btn_new.setToolTip("创建空白流程")
    self._btn_new.clicked.connect(self._new_workflow)
    self._btn_save = QPushButton("保存")
    self._btn_save.setToolTip("保存到本地，执行页才能选到")
    self._btn_save.clicked.connect(self._save_workflow)
    self._btn_delete = QPushButton("删除")
    self._btn_delete.clicked.connect(self._delete_workflow)
    self._btn_template = QPushButton("加载示例模板")
    self._btn_template.setToolTip("生成跨境发货示例步骤，再按你的界面改")
    self._btn_template.clicked.connect(self._guided_template)
    for w in (
      self._btn_new,
      self._btn_save,
      self._btn_delete,
      self._btn_template,
    ):
      file_row.addWidget(w)
    root.addLayout(file_row)

    add_box = QGroupBox("添加节点 — 点击按钮开始录制该步骤")
    grid = QVBoxLayout(add_box)
    defs: List[tuple[str, str, callable]] = [
      ("① 切换窗口", "先切到淘宝或发货平台", self._add_switch_window),
      ("② 录制点击", "相对窗口(推荐)或屏幕绝对坐标", self._add_click),
      ("③ OCR 区域", "框选姓名/电话/地址所在区域", self._add_capture_ocr),
      ("④ 等待", "等页面加载", self._add_wait),
      ("⑤ 复制字段", "把手机号等放进剪贴板", self._add_copy_field),
      ("⑥ 粘贴", "在输入框 Cmd/Ctrl+V", self._add_paste),
      ("⑦ 键入文字", "输入固定字或上下文字段", self._add_type_text),
      ("⑧ 查数据库", "按手机号查是否老客户", self._add_db_check),
      ("⑨ 存数据库", "新客户写入本地库", self._add_db_save),
      ("备注", "仅说明，运行时会跳过", self._add_comment),
    ]
    row1, row2 = QHBoxLayout(), QHBoxLayout()
    for i, (label, tip, slot) in enumerate(defs):
      b = QPushButton(label)
      b.setToolTip(tip)
      b.clicked.connect(slot)
      (row1 if i < 5 else row2).addWidget(b)
    grid.addLayout(row1)
    grid.addLayout(row2)
    root.addWidget(add_box)

    list_row = QHBoxLayout()
    self._steps_list = QListWidget()
    self._steps_list.setToolTip("从上到下为执行顺序，可用右侧按钮调整")
    list_row.addWidget(self._steps_list, 1)
    col = QVBoxLayout()
    for text, slot in (
      ("上移", self._move_step_up),
      ("下移", self._move_step_down),
      ("删除", self._remove_step),
      ("重命名", self._rename_step),
    ):
      b = QPushButton(text)
      b.clicked.connect(slot)
      col.addWidget(b)
    col.addStretch()
    list_row.addLayout(col)
    root.addLayout(list_row, 1)

    self._status = QLabel("就绪")
    self._status.setWordWrap(True)
    self._status.setStyleSheet(
      "background: #f8fafc; border: 1px solid #e2e8f0; padding: 8px; border-radius: 6px;"
    )
    root.addWidget(self._status)

  def _set_status(self, text: str) -> None:
    self._status.setText(text)

  def _minimize_app(self) -> None:
    w = self.window()
    if w:
      w.showMinimized()

  def _restore_app(self) -> None:
    w = self.window()
    if w:
      w.showNormal()
      w.raise_()
      w.activateWindow()

  def _reload_workflow_list(self) -> None:
    self._workflow_combo.blockSignals(True)
    self._workflow_combo.clear()
    for wf in self._store.list_all():
      self._workflow_combo.addItem(wf.name, wf.id)
    self._workflow_combo.blockSignals(False)
    if self._store.list_all():
      self._workflow_combo.setCurrentIndex(0)
      self._load_workflow(self._store.list_all()[0].id)
    else:
      self._new_workflow()

  def _on_workflow_selected(self, _idx: int) -> None:
    wid = self._workflow_combo.currentData()
    if wid:
      self._load_workflow(str(wid))

  def _load_workflow(self, workflow_id: str) -> None:
    try:
      self._workflow = self._store.load(workflow_id)
    except FileNotFoundError:
      return
    self._name_edit.setText(self._workflow.name)
    self._refresh_steps_list()
    self._set_status(f"已打开：{self._workflow.name}，共 {len(self._workflow.steps)} 步")

  def _new_workflow(self) -> None:
    self._workflow = Workflow(name="新发货流程")
    self._name_edit.setText(self._workflow.name)
    self._refresh_steps_list()
    self._set_status("新流程 — 请添加节点后点「保存」")

  def _save_workflow(self) -> None:
    if not self._workflow:
      return
    self._workflow.name = self._name_edit.text().strip() or "未命名流程"
    path = self._store.save(self._workflow)
    self._reload_workflow_list()
    idx = self._workflow_combo.findData(self._workflow.id)
    if idx >= 0:
      self._workflow_combo.setCurrentIndex(idx)
    self._set_status(f"已保存 ✓  可在「执行」页选择此流程。文件：{path}")
    self.workflows_changed.emit()

  def _delete_workflow(self) -> None:
    if not self._workflow:
      return
    if (
      QMessageBox.question(self, "确认", f"删除「{self._workflow.name}」？")
      != QMessageBox.StandardButton.Yes
    ):
      return
    self._store.delete(self._workflow.id)
    self._reload_workflow_list()
    self.workflows_changed.emit()

  def _refresh_steps_list(self) -> None:
    self._steps_list.clear()
    if not self._workflow:
      return
    for i, step in enumerate(self._workflow.steps, start=1):
      item = QListWidgetItem(f"{i}. {step.display_name()} — {summarize_step(step)}")
      item.setData(Qt.ItemDataRole.UserRole, step.id)
      self._steps_list.addItem(item)

  def _selected_step_index(self) -> int:
    return self._steps_list.currentRow()

  def _append_step(self, step: WorkflowStep) -> None:
    if not self._workflow:
      return
    self._workflow.steps.append(step)
    self._refresh_steps_list()
    self._steps_list.setCurrentRow(len(self._workflow.steps) - 1)
    self._set_status(f"已添加节点：{step.display_name()} — 记得点「保存」")

  def _move_step_up(self) -> None:
    if not self._workflow:
      return
    i = self._selected_step_index()
    if i <= 0:
      return
    self._workflow.steps[i - 1], self._workflow.steps[i] = (
      self._workflow.steps[i],
      self._workflow.steps[i - 1],
    )
    self._refresh_steps_list()
    self._steps_list.setCurrentRow(i - 1)

  def _move_step_down(self) -> None:
    if not self._workflow:
      return
    i = self._selected_step_index()
    if i < 0 or i >= len(self._workflow.steps) - 1:
      return
    self._workflow.steps[i + 1], self._workflow.steps[i] = (
      self._workflow.steps[i],
      self._workflow.steps[i + 1],
    )
    self._refresh_steps_list()
    self._steps_list.setCurrentRow(i + 1)

  def _remove_step(self) -> None:
    if not self._workflow:
      return
    i = self._selected_step_index()
    if i < 0:
      return
    del self._workflow.steps[i]
    self._refresh_steps_list()

  def _rename_step(self) -> None:
    if not self._workflow:
      return
    i = self._selected_step_index()
    if i < 0:
      return
    step = self._workflow.steps[i]
    text, ok = QInputDialog.getText(self, "重命名", "显示名称", text=step.label)
    if ok and text is not None:
      step.label = text.strip()
      self._refresh_steps_list()

  def _pick_window_dialog(self, title: str) -> Optional[WindowInfo]:
    win = pick_window_dialog(self, self._wm, title)
    if not win:
      QMessageBox.warning(self, "没有窗口", "未检测到窗口。请先打开淘宝/浏览器。")
    return win

  def _window_params(self, win: WindowInfo) -> dict:
    short = win.title if len(win.title) <= 36 else win.title[:36] + "…"
    return {
      "window_id": win.id,
      "window_title": win.title,
      "title_contains": short,
      "owner": win.owner,
    }

  def _add_wait(self) -> None:
    sec, ok = QInputDialog.getDouble(self, "等待", "等待几秒？", 1.0, 0.1, 120.0, 1)
    if ok:
      self._append_step(WorkflowStep(StepKind.WAIT, label="等待", params={"seconds": sec}))

  def _add_click(self) -> None:
    msg = QMessageBox(self)
    msg.setWindowTitle("录制点击")
    msg.setText("选择坐标类型")
    msg.setInformativeText(
      "相对窗口（推荐）：窗口移动后仍能点对；会先置顶目标窗口。\n"
      "屏幕绝对坐标：仅当按钮在屏幕上位置固定不变时用。"
    )
    rel_btn = msg.addButton("相对窗口（推荐）", QMessageBox.ButtonRole.AcceptRole)
    abs_btn = msg.addButton("屏幕绝对坐标", QMessageBox.ButtonRole.ActionRole)
    cancel_btn = msg.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    msg.exec()
    clicked = msg.clickedButton()
    if clicked is None or clicked == cancel_btn:
      return
    if clicked == rel_btn:
      win = self._pick_window_dialog("选择要点击的窗口")
      if win:
        self._start_click_relative(win)
    elif clicked == abs_btn:
      self._start_click_absolute()

  def _start_click_absolute(self) -> None:
    self._minimize_app()
    self._set_status("录制点击（屏幕坐标）：单击 → 拖动红点 → 确认")
    picker = ClickRecordOverlay()
    picker.point_confirmed.connect(self._on_absolute_click)
    picker.pick_cancelled.connect(self._on_pick_cancelled)
    picker.destroyed.connect(self._restore_app)
    self._active_overlay = picker
    picker.show()

  def _start_click_relative(self, win: WindowInfo) -> None:
    ok = QMessageBox.question(
      self,
      "准备录制点击",
      f"将把窗口置于最前：\n\n「{win.title}」\n\n"
      "亮色区域=该窗口，请在窗口内点击目标按钮，\n"
      "可拖动红点微调。\n\n继续？",
      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    if ok != QMessageBox.StandardButton.Yes:
      return

    self._minimize_app()
    self._set_status(f"录制点击（相对窗口）：{win.title[:28]}…")

    def on_ok(sx: int, sy: int) -> None:
      self._restore_app()
      refreshed = self._wm.find_by_id(win.id) or win
      rel_x, rel_y = sx - refreshed.left, sy - refreshed.top
      self._append_step(
        WorkflowStep(
          StepKind.CLICK,
          label="点击(相对窗口)",
          params={
            "use_window_relative": True,
            "rel_x": rel_x,
            "rel_y": rel_y,
            **self._window_params(refreshed),
          },
        )
      )
      self._set_status(f"已录制相对坐标 ({rel_x}, {rel_y})")

    self._active_overlay = ClickRecordOverlay.start_for_window(
      win,
      self._wm,
      on_confirmed=on_ok,
      on_cancelled=self._on_pick_cancelled,
    )
    self._active_overlay.destroyed.connect(self._restore_app)

  def _on_absolute_click(self, x: int, y: int) -> None:
    self._restore_app()
    self._append_step(
      WorkflowStep(
        StepKind.CLICK,
        label="点击(屏幕)",
        params={"x": x, "y": y, "use_window_relative": False},
      )
    )
    self._set_status(f"已录制屏幕坐标 ({x}, {y})")

  def _on_pick_cancelled(self) -> None:
    self._restore_app()
    self._set_status("已取消拾取")

  def _add_switch_window(self) -> None:
    win = self._pick_window_dialog("切换到哪个窗口？")
    if win:
      self._append_step(
        WorkflowStep(
          StepKind.SWITCH_WINDOW,
          label=f"切换: {win.title[:20]}",
          params={**self._window_params(win), "after_focus_wait": 0.8},
        )
      )

  def _add_capture_ocr(self) -> None:
    win = self._pick_window_dialog("OCR：选择要识别的窗口（如淘宝订单详情）")
    if not win:
      return
    ok = QMessageBox.question(
      self,
      "准备框选 OCR 区域",
      f"将把窗口置于最前：\n\n「{win.title}」\n\n"
      "然后：亮色区域=该窗口，其余变暗。\n"
      "请在窗口内拖动框选姓名/电话/地址区域。\n\n继续？",
      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
    )
    if ok != QMessageBox.StandardButton.Yes:
      return

    self._minimize_app()
    self._set_status(f"OCR 框选：{win.title[:28]}…（窗口已置顶）")

    def on_region(left: int, top: int, width: int, height: int) -> None:
      self._on_region_ok(win, left, top, width, height)

    self._active_overlay = RegionSelectorOverlay.start_for_window(
      win,
      self._wm,
      on_confirmed=on_region,
      on_cancelled=self._on_pick_cancelled,
    )
    self._active_overlay.destroyed.connect(self._restore_app)

  def _on_region_ok(
    self, win: WindowInfo, left: int, top: int, width: int, height: int
  ) -> None:
    self._restore_app()
    refreshed = self._wm.find_by_id(win.id) or win
    self._append_step(
      WorkflowStep(
        StepKind.CAPTURE_OCR,
        label="OCR 识别",
        params={
          **self._window_params(refreshed),
          "region": {
            "rel_left": left,
            "rel_top": top,
            "rel_width": width,
            "rel_height": height,
          },
        },
      )
    )
    self._set_status(f"已添加 OCR 区域 ({left},{top}) {width}×{height}")

  def _add_copy_field(self) -> None:
    field, ok = QInputDialog.getItem(
      self, "复制到剪贴板", "选择字段", list(CONTEXT_FIELDS), 0, False
    )
    if ok:
      self._append_step(
        WorkflowStep(StepKind.COPY_FIELD, label=f"复制 {field}", params={"field": field})
      )

  def _add_paste(self) -> None:
    self._append_step(WorkflowStep(StepKind.PASTE, label="粘贴", params={}))

  def _add_type_text(self) -> None:
    dlg = QDialog(self)
    dlg.setWindowTitle("键入文字")
    form = QFormLayout(dlg)
    src = QComboBox()
    src.addItems(["从上下文字段", "固定文字"])
    fld = QComboBox()
    fld.addItems(list(CONTEXT_FIELDS))
    literal = QLineEdit()
    form.addRow("来源", src)
    form.addRow("字段", fld)
    form.addRow("固定内容", literal)
    btns = QDialogButtonBox(
      QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    form.addRow(btns)
    if dlg.exec() != QDialog.DialogCode.Accepted:
      return
    if src.currentIndex() == 0:
      self._append_step(
        WorkflowStep(
          StepKind.TYPE_TEXT,
          label="键入字段",
          params={"source": "field", "field": fld.currentText()},
        )
      )
    else:
      self._append_step(
        WorkflowStep(
          StepKind.TYPE_TEXT,
          label="键入",
          params={"source": "literal", "text": literal.text()},
        )
      )

  def _add_db_check(self) -> None:
    self._append_step(WorkflowStep(StepKind.DB_CHECK, label="查数据库", params={}))

  def _add_db_save(self) -> None:
    self._append_step(WorkflowStep(StepKind.DB_SAVE, label="存数据库", params={}))

  def _add_comment(self) -> None:
    text, ok = QInputDialog.getMultiLineText(self, "备注", "写给自己看的说明")
    if ok:
      self._append_step(WorkflowStep(StepKind.COMMENT, label="备注", params={"text": text}))

  def _guided_template(self) -> None:
    if not self._workflow:
      self._new_workflow()
    self._workflow.name = "淘宝跨境发货（模板）"
    self._name_edit.setText(self._workflow.name)
    self._workflow.steps = [
      WorkflowStep(
        StepKind.COMMENT,
        label="说明",
        params={"text": "请把「切换窗口」「点击」「OCR」改成你的真实界面"},
      ),
      WorkflowStep(
        StepKind.SWITCH_WINDOW,
        label="1. 淘宝",
        params={"title_contains": "淘宝", "after_focus_wait": 1.0},
      ),
      WorkflowStep(
        StepKind.COMMENT,
        label="提示",
        params={"text": "在此后添加：录制点击 → 去发货"},
      ),
      WorkflowStep(
        StepKind.COMMENT,
        label="提示",
        params={"text": "在此后添加：OCR 框选收货信息"},
      ),
      WorkflowStep(StepKind.DB_CHECK, label="2. 查本地库"),
      WorkflowStep(
        StepKind.SWITCH_WINDOW,
        label="3. 发货平台",
        params={"title_contains": "发货", "after_focus_wait": 1.0},
      ),
      WorkflowStep(StepKind.COPY_FIELD, label="4. 复制手机", params={"field": "phone"}),
      WorkflowStep(StepKind.PASTE, label="5. 粘贴"),
      WorkflowStep(StepKind.DB_SAVE, label="6. 保存新客户"),
    ]
    self._refresh_steps_list()
    self._set_status("已加载模板 — 请逐条添加真实的点击/OCR 节点，然后保存")
