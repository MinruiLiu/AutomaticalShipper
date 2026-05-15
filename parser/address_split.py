from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

# 直辖市：cpca 常把「市」解析为「市辖区」，展示时改为与省一致
MUNICIPALITIES = frozenset({"北京市", "上海市", "天津市", "重庆市"})

# OCR 常出现「上海上海市」等重复，合并后再交给 cpca
_REGION_PREFIX_FIXES = (
  (re.compile(r"上海上海市"), "上海市"),
  (re.compile(r"北京北京市"), "北京市"),
  (re.compile(r"天津天津市"), "天津市"),
  (re.compile(r"重庆重庆市"), "重庆市"),
)


@dataclass
class AddressParts:
  province: Optional[str] = None
  city: Optional[str] = None
  district: Optional[str] = None
  address_detail: Optional[str] = None

  def joined(self) -> str:
    parts: list[str] = []
    if self.province:
      parts.append(self.province)
    if self.city and self.city != self.province:
      parts.append(self.city)
    if self.district:
      parts.append(self.district)
    if self.address_detail:
      parts.append(self.address_detail)
    return "".join(parts)

  def is_structured(self) -> bool:
    return bool(self.province or self.city or self.district)


def _clean_cell(val: object) -> Optional[str]:
  if val is None:
    return None
  s = str(val).strip()
  if not s or s.lower() == "nan":
    return None
  return s


def _normalize_city(province: Optional[str], city: Optional[str]) -> Optional[str]:
  if not city:
    return city
  if city == "市辖区" and province in MUNICIPALITIES:
    return province
  return city


def normalize_address_text(text: str) -> str:
  """修正 OCR 重复省名（如 上海上海市 → 上海市），保留括号备注等正文。"""
  out = (text or "").strip()
  for pattern, repl in _REGION_PREFIX_FIXES:
    out = pattern.sub(repl, out)
  return out


def split_address(address: str) -> AddressParts:
  """
  将完整地址拆为：省、市、区（县/县级市等）、详细地址（不含前三段）。
  依赖 cpca 内置行政区划数据，离线运行。
  """
  text = normalize_address_text((address or "").strip())
  if not text:
    return AddressParts()

  try:
    import cpca
  except ImportError as exc:
    raise ImportError(
      "地址解析需要 cpca。请执行: pip install cpca"
    ) from exc

  df = cpca.transform([text])
  if df.empty:
    return AddressParts(address_detail=text)

  row = df.iloc[0]
  province = _clean_cell(row.get("省"))
  city = _normalize_city(province, _clean_cell(row.get("市")))
  district = _clean_cell(row.get("区"))
  detail = _clean_cell(row.get("地址"))

  if not province and not city and not district and not detail:
    return AddressParts(address_detail=text)

  if not detail and text:
    # cpca 未能切出剩余段时，手动去掉已知前缀
    remainder = text
    for prefix in (province, city, district):
      if prefix and remainder.startswith(prefix):
        remainder = remainder[len(prefix) :]
    detail = remainder.strip() or None

  return AddressParts(
    province=province,
    city=city,
    district=district,
    address_detail=detail,
  )
