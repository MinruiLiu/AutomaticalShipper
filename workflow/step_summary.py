from __future__ import annotations

from workflow.models import STEP_LABELS, StepKind, WorkflowStep


def summarize_step(step: WorkflowStep) -> str:
  p = step.params
  k = step.kind

  if k == StepKind.WAIT:
    return f"等待 {p.get('seconds', 1)} 秒"
  if k == StepKind.CLICK:
    if p.get("use_window_relative"):
      return f"点击窗口内 ({p.get('rel_x')}, {p.get('rel_y')})"
    return f"点击屏幕 ({p.get('x')}, {p.get('y')})"
  if k == StepKind.SWITCH_WINDOW:
    t = p.get("title_contains") or p.get("window_title") or p.get("window_id") or "?"
    return f"切换窗口: {t}"
  if k == StepKind.CAPTURE_OCR:
    r = p.get("region") or {}
    return f"OCR 区域 {r.get('rel_width', '?')}×{r.get('rel_height', '?')}"
  if k == StepKind.COPY_FIELD:
    return f"复制字段 → 剪贴板: {p.get('field', 'phone')}"
  if k == StepKind.PASTE:
    return "粘贴 (Cmd/Ctrl+V)"
  if k == StepKind.TYPE_TEXT:
    if p.get("source") == "literal":
      return f"键入文字: {str(p.get('text', ''))[:20]}"
    return f"键入字段: {p.get('field', 'phone')}"
  if k == StepKind.DB_CHECK:
    return "按手机号查询本地库"
  if k == StepKind.DB_SAVE:
    return "保存当前识别到数据库"
  if k == StepKind.COMMENT:
    return f"备注: {p.get('text', '')[:40]}"
  return STEP_LABELS.get(k, k.value)
