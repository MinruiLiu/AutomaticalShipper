from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional


def app_data_dir() -> Path:
  base = Path.home() / ".automatical_shipper"
  base.mkdir(parents=True, exist_ok=True)
  return base


@dataclass
class RegionConfig:
  rel_left: int
  rel_top: int
  rel_width: int
  rel_height: int


@dataclass
class AppConfig:
  window_id: Optional[str] = None
  window_title: Optional[str] = None
  region: Optional[RegionConfig] = None
  poll_interval_sec: float = 3.0

  @classmethod
  def load(cls, path: Optional[Path] = None) -> "AppConfig":
    p = path or (app_data_dir() / "config.json")
    if not p.exists():
      return cls()
    data = json.loads(p.read_text(encoding="utf-8"))
    region = None
    if data.get("region"):
      region = RegionConfig(**data["region"])
    return cls(
      window_id=data.get("window_id"),
      window_title=data.get("window_title"),
      region=region,
      poll_interval_sec=float(data.get("poll_interval_sec", 3.0)),
    )

  def save(self, path: Optional[Path] = None) -> None:
    p = path or (app_data_dir() / "config.json")
    payload = {
      "window_id": self.window_id,
      "window_title": self.window_title,
      "poll_interval_sec": self.poll_interval_sec,
      "region": asdict(self.region) if self.region else None,
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
