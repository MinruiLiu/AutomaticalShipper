from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class RunContext:
  """单次流程运行时的变量池。"""

  vars: Dict[str, Any] = field(default_factory=dict)
  db_exists: Optional[bool] = None
  last_error: Optional[str] = None

  def set_parsed(
    self,
    phone: Optional[str] = None,
    name: Optional[str] = None,
    id_number: Optional[str] = None,
    address: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address_detail: Optional[str] = None,
    raw_text: Optional[str] = None,
    ocr_text: Optional[str] = None,
  ) -> None:
    if phone is not None:
      self.vars["phone"] = phone
    if name is not None:
      self.vars["name"] = name
    if id_number is not None:
      self.vars["id_number"] = id_number
    if address is not None:
      self.vars["address"] = address
    if province is not None:
      self.vars["province"] = province
    if city is not None:
      self.vars["city"] = city
    if district is not None:
      self.vars["district"] = district
    if address_detail is not None:
      self.vars["address_detail"] = address_detail
    if raw_text is not None:
      self.vars["raw_text"] = raw_text
    if ocr_text is not None:
      self.vars["ocr_text"] = ocr_text

  def get_field(self, field_name: str) -> str:
    val = self.vars.get(field_name)
    return "" if val is None else str(val)
