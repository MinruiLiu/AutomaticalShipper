from __future__ import annotations

from typing import Callable, Optional, Tuple

from PyQt6.QtCore import QPoint, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QLabel, QWidget

from automation.focus import focus_window
from ui.confirm_bar import PickerConfirmBar
from ui.cursors import click_cursor
from window.manager import WindowManager
from window.models import WindowInfo

_MARKER_HIT_RADIUS = 22


class ClickRecordOverlay(QWidget):
  """
  录制点击坐标（可拖动红点微调）：
  - 相对窗口：置顶 + 窗口透亮 / 其余变暗，保存相对窗口坐标
  - 屏幕绝对：全屏变暗，保存屏幕坐标
  """

  point_confirmed = pyqtSignal(int, int)  # 屏幕逻辑坐标 (x, y)
  pick_cancelled = pyqtSignal()

  def __init__(
    self,
    target_window: Optional[WindowInfo] = None,
    window_manager: Optional[WindowManager] = None,
    parent: Optional[QWidget] = None,
  ) -> None:
    super().__init__(parent)
    self._wm = window_manager
    self._window_id = target_window.id if target_window else None
    self._win = target_window
    self._window_mode = target_window is not None

    self._state = "picking"
    self._marker: Optional[Tuple[int, int]] = None
    self._dragging = False
    self._confirm_bar: Optional[PickerConfirmBar] = None

    self.setWindowFlags(
      Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint,
    )
    self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    self.setCursor(click_cursor())
    self._fit_fullscreen()

    if self._window_mode and target_window:
      short = (
        target_window.title[:36] + "…"
        if len(target_window.title) > 36
        else target_window.title
      )
      hint = (
        f"【录制点击 · 相对窗口】目标：{short}\n"
        "① 在亮色窗口内单击目标按钮\n"
        "② 拖动红色准星微调\n"
        "③ 底部点「确认」  ·  Esc 取消"
      )
      style = (
        "color: #ecfdf5; background: rgba(6,95,70,230); padding: 12px 18px;"
        "border-radius: 10px; font-size: 13px;"
      )
    else:
      hint = (
        "【录制点击 · 屏幕绝对坐标】\n"
        "① 在目标按钮上单击\n"
        "② 拖动红色准星微调\n"
        "③ 底部点「确认」  ·  Esc 取消"
      )
      style = (
        "color: #fff1f2; background: rgba(190,18,60,230); padding: 12px 18px;"
        "border-radius: 10px; font-size: 13px;"
      )
    self._hint = QLabel(hint, self)
    self._hint.setStyleSheet(style)
    self._hint.setFont(QFont("", 13))
    self._hint.adjustSize()
    self._hint.move(16, 16)

  @classmethod
  def start_for_window(
    cls,
    win: WindowInfo,
    window_manager: WindowManager,
    on_confirmed: Callable[[int, int], None],
    on_cancelled: Optional[Callable[[], None]] = None,
  ) -> "ClickRecordOverlay":
    """置顶目标窗口后打开相对坐标录制层。"""
    overlay = cls(target_window=win, window_manager=window_manager)
    overlay.point_confirmed.connect(on_confirmed)
    if on_cancelled:
      overlay.pick_cancelled.connect(on_cancelled)

    def _show() -> None:
      overlay._refresh_window()
      overlay._fit_fullscreen()
      overlay.show()

    def _focus_then_show() -> None:
      focus_window(overlay._refresh_window() or win)
      QTimer.singleShot(450, _show)

    QTimer.singleShot(80, _focus_then_show)
    return overlay

  def _fit_fullscreen(self) -> None:
    screen = QGuiApplication.primaryScreen()
    if screen:
      self.setGeometry(screen.geometry())

  def _refresh_window(self) -> Optional[WindowInfo]:
    if not self._window_id or not self._wm:
      return self._win
    found = self._wm.find_by_id(self._window_id)
    if found:
      self._win = found
    return self._win

  def _window_screen_rect(self) -> Optional[QRect]:
    if not self._win:
      return None
    w = self._refresh_window()
    assert w is not None
    return QRect(w.left, w.top, w.width, w.height)

  def _window_local_rect(self) -> Optional[QRect]:
    wr = self._window_screen_rect()
    if not wr:
      return None
    g = self.geometry()
    return QRect(
      wr.left() - g.x(),
      wr.top() - g.y(),
      wr.width(),
      wr.height(),
    )

  def _marker_local(self) -> Optional[QPoint]:
    if not self._marker:
      return None
    g = self.geometry()
    return QPoint(self._marker[0] - g.x(), self._marker[1] - g.y())

  def _clamp_to_window(self, sx: int, sy: int) -> Tuple[int, int]:
    wr = self._window_screen_rect()
    if not wr:
      return sx, sy
    x = max(wr.left() + 2, min(sx, wr.right() - 2))
    y = max(wr.top() + 2, min(sy, wr.bottom() - 2))
    return x, y

  def _set_marker(self, sx: int, sy: int) -> None:
    if self._window_mode:
      sx, sy = self._clamp_to_window(sx, sy)
    self._marker = (sx, sy)
    self.update()
    if self._confirm_bar:
      self._confirm_bar.set_detail(self._detail_text())

  def _detail_text(self) -> str:
    if not self._marker:
      return ""
    sx, sy = self._marker
    if self._window_mode and self._win:
      w = self._refresh_window()
      if w:
        rx, ry = sx - w.left, sy - w.top
        return (
          f"相对窗口 ({rx}, {ry})  ·  屏幕 ({sx}, {sy}) — 可拖动红点微调后确认"
        )
    return f"屏幕绝对坐标 ({sx}, {sy}) — 可拖动红点微调后确认"

  def paintEvent(self, _event) -> None:
    p = QPainter(self)
    p.fillRect(self.rect(), QColor(0, 0, 0, 165))

    wl = self._window_local_rect()
    if wl and self._window_mode:
      p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
      p.fillRect(wl, Qt.GlobalColor.transparent)
      p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
      p.setPen(QPen(QColor(52, 211, 153), 3))
      p.drawRect(wl)

    if self._marker:
      lp = self._marker_local()
      if lp:
        p.setPen(QPen(QColor(255, 70, 70), 3))
        p.setBrush(QColor(255, 70, 70, 200))
        p.drawEllipse(lp, 10, 10)
        p.drawLine(lp.x() - 20, lp.y(), lp.x() + 20, lp.y())
        p.drawLine(lp.x(), lp.y() - 20, lp.x(), lp.y() + 20)
        p.setPen(QPen(QColor(255, 255, 255)))
        p.drawText(lp.x() + 14, lp.y() - 14, f"({self._marker[0]}, {self._marker[1]})")

  def _near_marker(self, gpos: QPoint) -> bool:
    if not self._marker:
      return False
    mx, my = self._marker
    return (gpos.x() - mx) ** 2 + (gpos.y() - my) ** 2 <= _MARKER_HIT_RADIUS**2

  def _point_in_window(self, local_pt: QPoint) -> bool:
    wl = self._window_local_rect()
    return wl is not None and wl.contains(local_pt)

  def mousePressEvent(self, event) -> None:
    if event.button() != Qt.MouseButton.LeftButton:
      return
    gpos = QCursor.pos()

    if self._state == "adjusting" and self._near_marker(gpos):
      self._dragging = True
      self.setCursor(Qt.CursorShape.SizeAllCursor)
      return

    if self._state != "picking":
      return

    if self._window_mode:
      local = self.mapFromGlobal(gpos)
      if not self._point_in_window(local):
        return

    self._set_marker(gpos.x(), gpos.y())
    self._state = "adjusting"
    self._show_confirm_bar()

  def mouseMoveEvent(self, _event) -> None:
    gpos = QCursor.pos()
    if self._state == "adjusting" and self._dragging and self._marker:
      self._set_marker(gpos.x(), gpos.y())
      self.setCursor(Qt.CursorShape.SizeAllCursor)
      return
    if self._state == "adjusting" and self._marker and self._near_marker(gpos):
      self.setCursor(Qt.CursorShape.SizeAllCursor)
    else:
      self.setCursor(click_cursor())

  def mouseReleaseEvent(self, event) -> None:
    if event.button() == Qt.MouseButton.LeftButton:
      self._dragging = False

  def _show_confirm_bar(self) -> None:
    if self._confirm_bar:
      self._confirm_bar.close()
    self._confirm_bar = PickerConfirmBar()
    self._confirm_bar.set_detail(self._detail_text())
    self._confirm_bar.confirmed.connect(self._on_confirmed)
    self._confirm_bar.retry.connect(self._on_retry)
    self._confirm_bar.cancelled.connect(self._on_cancel)
    self._position_confirm_bar()
    self._confirm_bar.show()

  def _position_confirm_bar(self) -> None:
    if not self._confirm_bar:
      return
    self._confirm_bar.adjustSize()
    g = self.geometry()
    bx = g.x() + (g.width() - self._confirm_bar.width()) // 2
    if self._window_mode:
      wr = self._window_screen_rect()
      by = (wr.bottom() - self._confirm_bar.height() - 12) if wr else g.bottom() - 80
    else:
      by = g.y() + g.height() - self._confirm_bar.height() - 40
    self._confirm_bar.move(bx, by)

  def _on_confirmed(self) -> None:
    if self._marker:
      if self._window_mode:
        self._refresh_window()
      self.point_confirmed.emit(self._marker[0], self._marker[1])
    self._cleanup()

  def _on_retry(self) -> None:
    if self._confirm_bar:
      self._confirm_bar.close()
      self._confirm_bar = None
    self._marker = None
    self._state = "picking"
    self._dragging = False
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
