from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

from config import app_data_dir
from workflow.models import Workflow


class WorkflowStore:
  def __init__(self, base_dir: Optional[Path] = None) -> None:
    self.base_dir = base_dir or (app_data_dir() / "workflows")
    self.base_dir.mkdir(parents=True, exist_ok=True)

  def _path(self, workflow_id: str) -> Path:
    return self.base_dir / f"{workflow_id}.json"

  def list_all(self) -> List[Workflow]:
    out: List[Workflow] = []
    for p in sorted(self.base_dir.glob("*.json")):
      try:
        out.append(self.load(p.stem))
      except (json.JSONDecodeError, KeyError):
        continue
    out.sort(key=lambda w: w.name.lower())
    return out

  def load(self, workflow_id: str) -> Workflow:
    path = self._path(workflow_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    return Workflow.from_dict(data)

  def save(self, workflow: Workflow) -> Path:
    path = self._path(workflow.id)
    path.write_text(
      json.dumps(workflow.to_dict(), ensure_ascii=False, indent=2),
      encoding="utf-8",
    )
    return path

  def delete(self, workflow_id: str) -> bool:
    path = self._path(workflow_id)
    if path.exists():
      path.unlink()
      return True
    return False
