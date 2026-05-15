from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QWidget

from automation.focus import focus_window
from ui.confirm_bar import PickerConfirmBar
from ui.cursors import region_cursor
from window.manager import WindowManager
from window.models import WindowInfo


class RegionSelectorOverlay(QWidget):
  """
  全屏暗化 + 目标窗口透亮，在窗口内拖动框选 OCR 区域（相对窗口左上角）。
  确认前会刷新窗口位置；开始前应将目标 App 置顶。
  """

  region_confirmed = pyqtSignal(int, int, int, int)  # rel_left, rel_top, w, h
  pick_cancelled = pyqtSignal()

  def __init__(
    self,
    target_window: WindowInfo,
    window_manager: Optional[WindowManager] = None,
    parent: Optional[QWidget] = None,
  ) -> None:
    super().__init__(parent)
    self._wm = window_manager
    self._window_id = target_window.id
    self._target = target_window
    self._origin: Optional[QPoint] = None
    self._selection: Optional[QRect] = None
    self._pending: Optional[QRect] = None
    self._confirm_bar: Optional[PickerConfirmBar] = None

    self.setWindowFlags(
      Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
    )
    self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    self.setCursor(region_cursor())
    self._fit_fullscreen()

    short = (
      target_window.title[:36] + "…"
      if len(target_window.title) > 36
      else target_window.title
    )
    self._hint = QLabel(
      f"【OCR 框选】目标：{short}\n"
      "在亮色窗口内按住拖动，框住姓名/电话/地址\n"
      "松开后点底部「确认」  ·  Esc 取消",
      self,
    )
    self._hint.setStyleSheet(
      "color: #ecfdf5; background: rgba(6,95,70,230); padding: 10px 16px;"
      "border-radius: 8px; font-size: 13px;"
    )
    self._hint.setFont(QFont("", 13))
    self._hint.adjustSize()
    self._hint.move(16, 16)

  @classmethod
  def start_for_window(
    cls,
    win: WindowInfo,
    window_manager: WindowManager,
    on_confirmed: Callable[[int, int, int, int], None],
    on_cancelled: Optional[Callable[[], None]] = None,
  ) -> "RegionSelectorOverlay":
    """置顶目标窗口后打开框选层。"""
    overlay = cls(win, window_manager=window_manager)
    overlay.region_confirmed.connect(on_confirmed)
    if on_cancelled:
      overlay.pick_cancelled.connect(on_cancelled)

    def _show() -> None:
      overlay._refresh_target()
      overlay._fit_fullscreen()
      overlay.show()

    def _focus_then_show() -> None:
      focus_window(overlay._refresh_target() or win)
      QTimer.singleShot(450, _show)

    QTimer.singleShot(80, _focus_then_show)
    return overlay

  def _fit_fullscreen(self) -> None:
    screen = QGuiApplication.primaryScreen()
    if screen:
      self.setGeometry(screen.geometry())

  def _refresh_target(self) -> WindowInfo:
    if self._wm:
      found = self._wm.find_by_id(self._window_id)
      if found:
        self._target = found
    return self._target

  def _window_screen_rect(self) -> QRect:
    w = self._refresh_target()
    return QRect(w.left, w.top, w.width, w.height)

  def _window_local_rect(self) -> QRect:
    wr = self._window_screen_rect()
    g = self.geometry()
    return QRect(
      wr.left() - g.x(),
      wr.top() - g.y(),
      wr.width(),
      wr.height(),
    )

  def showEvent(self, event) -> None:
    super().showEvent(event)
    self._refresh_target()
    self.raise_()
    self.activateWindow()
    self.setFocus()

  def paintEvent(self, _event) -> None:
    painter = QPainter(self)
    painter.fillRect(self.rect(), QColor(0, 0, 0, 165))

    wl = self._window_local_rect()
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
    painter.fillRect(wl, Qt.GlobalColor.transparent)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    painter.setPen(QPen(QColor(52, 211, 153), 3))
    painter.drawRect(wl)

    rect = self._selection or self._pending
    if rect and rect.width() > 2 and rect.height() > 2:
      painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
      painter.fillRect(rect, Qt.GlobalColor.transparent)
      painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
      painter.setPen(QPen(QColor(52, 211, 153), 3))
      painter.drawRect(rect)
      painter.setPen(QPen(QColor(255, 255, 255)))
      painter.drawText(
        rect.left() + 6,
        max(rect.top() - 8, 20),
        f"{rect.width()} × {rect.height()} px",
      )

  def _point_in_window(self, local_pt: QPoint) -> bool:
    return self._window_local_rect().contains(local_pt)

  def _clamp_rect_to_window(self, rect: QRect) -> QRect:
    wr = self._window_local_rect()
    inter = rect.intersected(wr)
    return inter.normalized()

  def mousePressEvent(self, event) -> None:
    if self._confirm_bar:
      return
    if event.button() != Qt.MouseButton.LeftButton:
      return
    pt = event.position().toPoint()
    if not self._point_in_window(pt):
      return
    self._origin = pt
    self._selection = QRect(self._origin, self._origin)
    self._pending = None
    self.update()

  def mouseMoveEvent(self, event) -> None:
    if self._confirm_bar or self._origin is None:
      return
    cur = event.position().toPoint()
    self._selection = self._clamp_rect_to_window(
      QRect(self._origin, cur).normalized()
    )
    self.update()

  def mouseReleaseEvent(self, event) -> None:
    if self._confirm_bar or event.button() != Qt.MouseButton.LeftButton:
      return
    if self._selection is None:
      return
    rect = self._selection.normalized()
    if rect.width() < 12 or rect.height() < 12:
      self._selection = None
      self.update()
      return
    self._pending = rect
    self._selection = None
    self.update()
    self._show_confirm_bar(rect)

  def _pending_to_window_relative(self) -> tuple[int, int, int, int]:
    if not self._pending:
      return 0, 0, 0, 0
    wr = self._window_local_rect()
    r = self._pending
    return (
      r.left() - wr.left(),
      r.top() - wr.top(),
      r.width(),
      r.height(),
    )

  def _show_confirm_bar(self, rect: QRect) -> None:
    rel_l, rel_t, rw, rh = self._pending_to_window_relative()
    self._confirm_bar = PickerConfirmBar()
    self._confirm_bar.set_detail(
      f"OCR 区域（相对窗口左上）：({rel_l}, {rel_t})，大小 {rw}×{rh} — 确认后生效"
    )
    self._confirm_bar.confirmed.connect(self._on_confirmed)
    self._confirm_bar.retry.connect(self._on_retry)
    self._confirm_bar.cancelled.connect(self._on_cancel)
    self._position_confirm_bar()
    self._confirm_bar.show()

  def _position_confirm_bar(self) -> None:
    if not self._confirm_bar:
      return
    self._confirm_bar.adjustSize()
    wr = self._window_screen_rect()
    bx = wr.left() + (wr.width() - self._confirm_bar.width()) // 2
    by = wr.bottom() - self._confirm_bar.height() - 12
    self._confirm_bar.move(max(wr.left(), bx), by)

  def _on_confirmed(self) -> None:
    if self._pending:
      self._refresh_target()
      l, t, w, h = self._pending_to_window_relative()
      self.region_confirmed.emit(l, t, w, h)
    self._cleanup()

  def _on_retry(self) -> None:
    if self._confirm_bar:
      self._confirm_bar.close()
      self._confirm_bar = None
    self._pending = None
    self._origin = None
    self.update()

  def _on_cancel(self) -> None:
    self.pick_cancelled.emit()
    self._cleanup()

  def _cleanup(self) -> None:
    if self._confirm_bar:
      self._confirm_bar.close()
      self._confirm_bar = None
    self.close()

  def keyPressEvent(self, event) -> None:
    if event.key() == Qt.Key.Key_Escape:
      self.pick_cancelled.emit()
      self._cleanup()
