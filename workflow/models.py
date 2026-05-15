from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class StepKind(str, Enum):
  WAIT = "wait"
  CLICK = "click"
  SWITCH_WINDOW = "switch_window"
  CAPTURE_OCR = "capture_ocr"
  COPY_FIELD = "copy_field"
  PASTE = "paste"
  TYPE_TEXT = "type_text"
  DB_CHECK = "db_check"
  DB_SAVE = "db_save"
  COMMENT = "comment"


# 流程上下文里可引用的字段名
CONTEXT_FIELDS = (
  "phone",
  "name",
  "id_number",
  "province",
  "city",
  "district",
  "address_detail",
  "address",
  "raw_text",
  "ocr_text",
)


STEP_LABELS: Dict[StepKind, str] = {
  StepKind.WAIT: "等待",
  StepKind.CLICK: "点击",
  StepKind.SWITCH_WINDOW: "切换窗口",
  StepKind.CAPTURE_OCR: "OCR 识别区域",
  StepKind.COPY_FIELD: "复制到剪贴板",
  StepKind.PASTE: "粘贴",
  StepKind.TYPE_TEXT: "键入文字",
  StepKind.DB_CHECK: "查询数据库(手机)",
  StepKind.DB_SAVE: "保存到数据库",
  StepKind.COMMENT: "备注(不执行)",
}


@dataclass
class RegionRect:
  rel_left: int
  rel_top: int
  rel_width: int
  rel_height: int

  def to_dict(self) -> dict:
    return {
      "rel_left": self.rel_left,
      "rel_top": self.rel_top,
      "rel_width": self.rel_width,
      "rel_height": self.rel_height,
    }

  @classmethod
  def from_dict(cls, d: dict) -> "RegionRect":
    return cls(
      int(d["rel_left"]),
      int(d["rel_top"]),
      int(d["rel_width"]),
      int(d["rel_height"]),
    )


@dataclass
class WorkflowStep:
  kind: StepKind
  id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
  label: str = ""
  params: Dict[str, Any] = field(default_factory=dict)

  def display_name(self) -> str:
    if self.label:
      return self.label
    base = STEP_LABELS.get(self.kind, self.kind.value)
    return f"{base} ({self.id})"

  def to_dict(self) -> dict:
    return {
      "id": self.id,
      "kind": self.kind.value,
      "label": self.label,
      "params": self.params,
    }

  @classmethod
  def from_dict(cls, d: dict) -> "WorkflowStep":
    return cls(
      id=d.get("id", uuid.uuid4().hex[:8]),
      kind=StepKind(d["kind"]),
      label=d.get("label", ""),
      params=d.get("params") or {},
    )


@dataclass
class Workflow:
  name: str
  id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
  description: str = ""
  steps: List[WorkflowStep] = field(default_factory=list)

  def to_dict(self) -> dict:
    return {
      "id": self.id,
      "name": self.name,
      "description": self.description,
      "steps": [s.to_dict() for s in self.steps],
    }

  @classmethod
  def from_dict(cls, d: dict) -> "Workflow":
    return cls(
      id=d.get("id", uuid.uuid4().hex[:12]),
      name=d.get("name", "未命名流程"),
      description=d.get("description", ""),
      steps=[WorkflowStep.from_dict(s) for s in d.get("steps", [])],
    )
