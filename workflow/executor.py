from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from PyQt6.QtGui import QGuiApplication

from automation.focus import focus_window
from automation.input import click_screen, paste_clipboard, type_text
from capture import screen as capture_screen_mod
from capture.screen import capture_window_region, image_mean_brightness
from config import app_data_dir
from db.store import CustomerStore
from ocr.engine import OcrEngine
from parser.extract import ParsedFields, parse_text
from window.manager import WindowManager
from window.models import WindowInfo
from workflow.context import RunContext
from workflow.models import RegionRect, StepKind, Workflow, WorkflowStep


LogFn = Callable[[str], None]
StopFn = Callable[[], bool]


@dataclass
class ExecutionResult:
  success: bool
  message: str
  steps_run: int = 0
  context: RunContext = field(default_factory=RunContext)


class WorkflowExecutor:
  def __init__(
    self,
    window_manager: WindowManager,
    customer_store: CustomerStore,
    ocr: Optional[OcrEngine] = None,
  ) -> None:
    self._wm = window_manager
    self._db = customer_store
    self._ocr = ocr or OcrEngine()

  def run(
    self,
    workflow: Workflow,
    log: Optional[LogFn] = None,
    should_stop: Optional[StopFn] = None,
  ) -> ExecutionResult:
    ctx = RunContext()
    steps_run = 0

    def _log(msg: str) -> None:
      if log:
        log(msg)

    for i, step in enumerate(workflow.steps):
      if should_stop and should_stop():
        return ExecutionResult(False, "用户已停止", steps_run, ctx)

      if step.kind == StepKind.COMMENT:
        _log(f"[{i + 1}] 备注: {step.params.get('text', '')}")
        continue

      _log(f"[{i + 1}] 执行: {step.display_name()}")
      try:
        self._run_step(step, ctx, _log)
      except Exception as exc:
        ctx.last_error = str(exc)
        return ExecutionResult(False, f"步骤失败: {exc}", steps_run, ctx)
      steps_run += 1
      time.sleep(0.1)

    return ExecutionResult(True, "流程完成", steps_run, ctx)

  def _run_step(self, step: WorkflowStep, ctx: RunContext, log: LogFn) -> None:
    p = step.params
    kind = step.kind

    if kind == StepKind.WAIT:
      sec = float(p.get("seconds", 1))
      log(f"  等待 {sec} 秒…")
      time.sleep(sec)
      return

    if kind == StepKind.SWITCH_WINDOW:
      win = self._resolve_window(p)
      if not win:
        raise RuntimeError("找不到目标窗口，请确认窗口已打开")
      if not focus_window(win):
        log("  警告: 无法自动置前，请手动切换到该窗口")
      else:
        log(f"  已切换: {win.title}")
      time.sleep(float(p.get("after_focus_wait", 0.5)))
      return

    if kind == StepKind.CLICK:
      x, y = self._resolve_click_xy(p)
      log(f"  点击 ({x}, {y})")
      click_screen(x, y)
      time.sleep(float(p.get("after_click_wait", 0.3)))
      return

    if kind == StepKind.CAPTURE_OCR:
      win = self._resolve_window(p)
      if not win:
        raise RuntimeError("OCR 步骤需要有效窗口")
      region = RegionRect.from_dict(p["region"])
      log(
        f"  截图窗口: {win.title[:50]}  区域=({region.rel_left}, {region.rel_top}) "
        f"{region.rel_width}×{region.rel_height}"
      )
      if not focus_window(win):
        log("  警告: 无法自动置顶，请确保目标窗口在最前且未被遮挡")
      time.sleep(0.45)
      win = self._resolve_window(p) or win
      img = capture_window_region(
        win, region.rel_left, region.rel_top, region.rel_width, region.rel_height
      )
      debug_dir = app_data_dir() / "debug"
      debug_dir.mkdir(parents=True, exist_ok=True)
      debug_path = debug_dir / "last_ocr.png"
      img.save(debug_path)
      brightness = image_mean_brightness(img)
      method = capture_screen_mod.last_capture_method or "未知"
      log(
        f"  截图完成: {img.size[0]}×{img.size[1]} px，平均亮度={brightness:.0f}，"
        f"方式={method}，预览: {debug_path}"
      )
      if brightness < 15:
        raise RuntimeError(
          "截图几乎全黑，OCR 无法识别。请检查：\n"
          "1) 系统设置→隐私与安全性→屏幕录制 已允许运行本程序的终端/Python\n"
          "2) 目标窗口在最前、框选区域有文字且未被其他窗口挡住\n"
          f"3) 打开截图预览确认: {debug_path}"
        )
      log("  OCR 识别中…（首次加载模型可能较慢）")
      text = self._ocr.recognize(img)
      parsed = parse_text(text)
      ctx.set_parsed(
        phone=parsed.phone,
        name=parsed.name,
        id_number=parsed.id_number,
        province=parsed.province,
        city=parsed.city,
        district=parsed.district,
        address_detail=parsed.address_detail,
        address=parsed.address,
        raw_text=parsed.raw_text,
        ocr_text=text,
      )
      self._log_ocr_result(log, text, parsed)
      return

    if kind == StepKind.COPY_FIELD:
      field_name = p.get("field", "phone")
      text = ctx.get_field(field_name)
      if not text:
        raise RuntimeError(f"上下文中没有字段: {field_name}")
      QGuiApplication.clipboard().setText(text)
      log(f"  已复制 [{field_name}]: {text[:40]}…" if len(text) > 40 else f"  已复制 [{field_name}]: {text}")
      return

    if kind == StepKind.PASTE:
      log("  粘贴 (Cmd/Ctrl+V)")
      paste_clipboard()
      time.sleep(float(p.get("after_paste_wait", 0.3)))
      return

    if kind == StepKind.TYPE_TEXT:
      source = p.get("source", "field")
      if source == "literal":
        text = str(p.get("text", ""))
      else:
        text = ctx.get_field(p.get("field", "phone"))
      if not text:
        raise RuntimeError("没有可输入的文字")
      log(f"  键入: {text[:30]}…" if len(text) > 30 else f"  键入: {text}")
      type_text(text)
      return

    if kind == StepKind.DB_CHECK:
      phone = ctx.get_field("phone")
      if not phone:
        raise RuntimeError("请先 OCR 识别出手机号")
      rec = self._db.get_by_phone(phone)
      ctx.db_exists = rec is not None
      ctx.vars["db_exists"] = ctx.db_exists
      if rec:
        ctx.set_parsed(
          name=rec.name,
          id_number=rec.id_number,
          address=rec.address,
          phone=rec.phone,
        )
        log(f"  数据库已有: {rec.name or '-'} / {rec.phone}")
      else:
        log(f"  数据库无此手机: {phone}")
      return

    if kind == StepKind.DB_SAVE:
      phone = ctx.get_field("phone")
      if not phone:
        raise RuntimeError("没有手机号可保存")
      self._db.upsert(
        phone=phone,
        name=ctx.get_field("name") or None,
        id_number=ctx.get_field("id_number") or None,
        province=ctx.get_field("province") or None,
        city=ctx.get_field("city") or None,
        district=ctx.get_field("district") or None,
        address_detail=ctx.get_field("address_detail") or None,
        address=ctx.get_field("address") or None,
        raw_text=ctx.get_field("raw_text") or None,
      )
      log(f"  已保存: {phone}")
      return

    raise RuntimeError(f"未知步骤类型: {kind}")

  @staticmethod
  def _log_ocr_result(log: LogFn, raw_text: str, parsed: ParsedFields) -> None:
    log("  ── OCR 原文 ──")
    if raw_text and raw_text.strip():
      for line in raw_text.strip().splitlines():
        log(f"    | {line}")
    else:
      log("    | （未识别到任何文字，请检查框选区域或窗口是否被遮挡）")
    log("  ── 解析结果 ──")
    log(f"    手机: {parsed.phone or '（无）'}")
    log(f"    姓名: {parsed.name or '（无）'}")
    log(f"    身份证: {parsed.id_number or '（无）'}")
    log(f"    省份: {parsed.province or '（无）'}")
    log(f"    城市: {parsed.city or '（无）'}")
    log(f"    区/县: {parsed.district or '（无）'}")
    detail = (parsed.address_detail or "").replace("\n", " ")
    if detail:
      log(f"    详细地址: {detail[:200]}{'…' if len(detail) > 200 else ''}")
    else:
      log("    详细地址: （无）")

  def _resolve_window(self, params: dict) -> Optional[WindowInfo]:
    wid = params.get("window_id")
    if wid:
      found = self._wm.find_by_id(str(wid))
      if found:
        return found
    title_contains = params.get("title_contains") or params.get("window_title")
    if title_contains:
      matches = self._wm.find_by_title_substring(str(title_contains))
      if matches:
        return matches[0]
    return None

  def _resolve_click_xy(self, params: dict) -> tuple[int, int]:
    if params.get("use_window_relative"):
      win = self._resolve_window(params)
      if not win:
        raise RuntimeError("相对点击：找不到目标窗口，请确认窗口已打开")
      return (
        win.left + int(params.get("rel_x", 0)),
        win.top + int(params.get("rel_y", 0)),
      )
    if "x" not in params or "y" not in params:
      raise RuntimeError("点击步骤缺少屏幕坐标 x, y")
    return int(params["x"]), int(params["y"])
