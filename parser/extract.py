from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from parser.address_split import AddressParts, normalize_address_text, split_address


PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
NAME_RE = re.compile(r"[\u4e00-\u9fff·]{2,8}")
COMPOUND_SURNAMES = (
  "欧阳",
  "太史",
  "端木",
  "上官",
  "司马",
  "东方",
  "独孤",
  "南宫",
  "万俟",
  "闻人",
  "夏侯",
  "诸葛",
  "尉迟",
  "公羊",
  "赫连",
  "澹台",
  "皇甫",
  "宗政",
  "濮阳",
  "公冶",
  "太叔",
  "申屠",
  "公孙",
  "慕容",
  "仲孙",
  "钟离",
  "长孙",
  "宇文",
  "司徒",
  "鲜于",
)
LABEL_WORDS = {
  "姓名",
  "收货人",
  "收件人",
  "联系人",
  "电话",
  "手机",
  "地址",
  "身份证",
  "证件",
  "省",
  "市",
  "区",
  "县",
  "街道",
  "详细地址",
  "所在地区",
}
ADDRESS_HINTS = ("省", "市", "区", "县", "镇", "乡", "村", "路", "街", "号", "栋", "室", "道", "弄")
NAME_BLOCK_HINTS = ADDRESS_HINTS + ("订单", "淘宝", "发货", "快递", "复制", "http", "www")


@dataclass
class ParsedFields:
  raw_text: str
  phones: List[str] = field(default_factory=list)
  id_numbers: List[str] = field(default_factory=list)
  name: Optional[str] = None
  province: Optional[str] = None
  city: Optional[str] = None
  district: Optional[str] = None
  address_detail: Optional[str] = None
  address: Optional[str] = None

  @property
  def phone(self) -> Optional[str]:
    return self.phones[0] if self.phones else None

  @property
  def id_number(self) -> Optional[str]:
    return self.id_numbers[0] if self.id_numbers else None


def parse_text(text: str) -> ParsedFields:
  normalized = _normalize_digits(text.replace(" ", "").replace("\u3000", ""))
  phones = list(dict.fromkeys(PHONE_RE.findall(normalized)))
  id_numbers = list(dict.fromkeys(ID_CARD_RE.findall(normalized)))
  name = _guess_name(text, phones, id_numbers)
  full_address = _guess_full_address(text, phones, id_numbers)
  name_hints = _collect_name_hints(text, phones, id_numbers, name)
  if full_address:
    full_address = normalize_address_text(full_address)
    full_address = _strip_trailing_recipient_name(full_address, name_hints)
  parts = split_address(full_address) if full_address else AddressParts()
  cpca_detail = _strip_trailing_recipient_name(parts.address_detail or "", name_hints) or None
  raw_detail = (
    _detail_from_raw(full_address, parts, name_hints) if full_address else None
  )
  detail = _merge_address_detail(cpca_detail, raw_detail)
  parts = AddressParts(
    province=parts.province,
    city=parts.city,
    district=parts.district,
    address_detail=detail,
  )
  address = parts.joined() or full_address
  return ParsedFields(
    raw_text=text,
    phones=phones,
    id_numbers=[i.upper() for i in id_numbers],
    name=name or (name_hints[0] if name_hints else None),
    province=parts.province,
    city=parts.city,
    district=parts.district,
    address_detail=parts.address_detail,
    address=address,
  )


def _normalize_digits(text: str) -> str:
  trans = str.maketrans("０１２３４５６７８９", "0123456789")
  return text.translate(trans)


def _guess_name(
  raw: str,
  phones: List[str],
  id_numbers: List[str],
) -> Optional[str]:
  for pattern in (
    r"(?:姓名|收货人|收件人|联系人)[:：\s]*([\u4e00-\u9fff·]{2,8})",
    r"(?:姓名|收货人|收件人|联系人)([\u4e00-\u9fff·]{2,8})",
  ):
    m = re.search(pattern, raw)
    if m:
      cand = m.group(1).strip()
      if cand and cand not in LABEL_WORDS:
        return cand

  for phone in phones:
    for pattern in (
      rf"([\u4e00-\u9fff·]{{2,8}})\s*{re.escape(phone)}",
      rf"{re.escape(phone)}\s*([\u4e00-\u9fff·]{{2,8}})",
    ):
      m = re.search(pattern, raw.replace(" ", ""))
      if m:
        cand = m.group(1)
        if _looks_like_name(cand, phones, id_numbers):
          return cand

  lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
  for i, line in enumerate(lines):
    if phones and any(p in line.replace(" ", "") for p in phones):
      for neighbor in (lines[i - 1] if i > 0 else None, lines[i + 1] if i + 1 < len(lines) else None):
        if not neighbor:
          continue
        cand = _name_from_line(neighbor, phones, id_numbers)
        if cand:
          return cand

  candidates: List[str] = []
  for line in lines:
    for cand in _names_in_line(line):
      if _looks_like_name(cand, phones, id_numbers):
        candidates.append(cand)
  if candidates:
    candidates.sort(key=lambda x: (len(x), x))
    return candidates[0]
  return None


def _names_in_line(line: str) -> List[str]:
  found: List[str] = []
  for surname in COMPOUND_SURNAMES:
    m = re.search(rf"({re.escape(surname)}[\u4e00-\u9fff]{{1,2}})", line)
    if m:
      found.append(m.group(1))
  for token in NAME_RE.findall(line):
    if len(token) <= 4:
      found.append(token)
  return found


def _name_from_line(line: str, phones: List[str], id_numbers: List[str]) -> Optional[str]:
  for cand in _names_in_line(line):
    if _looks_like_name(cand, phones, id_numbers):
      return cand
  return None


def _looks_like_name(cand: str, phones: List[str], id_numbers: List[str]) -> bool:
  if not cand or cand in LABEL_WORDS:
    return False
  if any(h in cand for h in NAME_BLOCK_HINTS):
    return False
  if any(p in cand for p in phones):
    return False
  if any(i in cand for i in id_numbers):
    return False
  if len(cand) < 2 or len(cand) > 8:
    return False
  return True


def _guess_full_address(
  raw: str,
  phones: List[str],
  id_numbers: List[str],
) -> Optional[str]:
  for pattern in (
    r"(?:地址|详细地址|收货地址|所在地区)[:：\s]*(.+)",
    r"(?:地址|详细地址|收货地址|所在地区)(.+)",
  ):
    m = re.search(pattern, raw, re.DOTALL)
    if m:
      block = m.group(1).strip()
      return _merge_address_lines(block, phones, id_numbers)

  chunks: List[str] = []
  for line in raw.splitlines():
    line = line.strip()
    if len(line) < 4:
      continue
    if not any(h in line for h in ADDRESS_HINTS):
      continue
    if ID_CARD_RE.search(line.replace(" ", "")):
      continue
    if any(w in line for w in ("订单", "淘宝", "发货", "快递", "去发货", "复制")):
      continue
    cleaned = _clean_address_line(line, phones, id_numbers)
    if PHONE_RE.search(cleaned):
      # 姓名+手机+地址同一行：去掉手机后若仍像地址则采用
      for p in phones:
        cleaned = cleaned.replace(p, "")
      cleaned = re.sub(r"^[\u4e00-\u9fff·]{2,8}", "", cleaned)
      cleaned = cleaned.strip()
    if len(cleaned) >= 4 and any(h in cleaned for h in ADDRESS_HINTS):
      chunks.append(cleaned)

  if not chunks:
    # 单行混排时从全文去掉手机/身份证后再试
    fallback = _clean_address_line(raw.replace("\n", ""), phones, id_numbers)
    for p in phones:
      fallback = fallback.replace(p, "")
    if any(h in fallback for h in ADDRESS_HINTS) and len(fallback) >= 6:
      return fallback
    return None

  merged = "".join(chunks)
  return _clean_address_line(merged, phones, id_numbers)


def _merge_address_lines(block: str, phones: List[str], id_numbers: List[str]) -> str:
  lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
  if len(lines) <= 1:
    return _clean_address_line(block.replace("\n", ""), phones, id_numbers)
  parts = [_clean_address_line(ln, phones, id_numbers) for ln in lines]
  return "".join(p for p in parts if p)


def _collect_name_hints(
  raw: str,
  phones: List[str],
  id_numbers: List[str],
  primary: Optional[str],
) -> List[str]:
  """收集应从地址中剔除的姓名（含「地址末尾，姓名，」等 OCR 排版）。"""
  hints: List[str] = []
  if primary:
    hints.append(primary)

  for line in raw.splitlines():
    line = line.strip()
    if not line:
      continue
    # 典型：共和新路…室，刘旻睿，
    for m in re.finditer(
      r"[，,]([\u4e00-\u9fff·]{2,4})[，,]?\s*$",
      line.replace(" ", ""),
    ):
      cand = m.group(1)
      if _looks_like_name(cand, phones, id_numbers):
        hints.append(cand)
    # 典型：刘旻睿，共和新路…
    for m in re.finditer(
      r"^([\u4e00-\u9fff·]{2,4})[，,]",
      line.replace(" ", ""),
    ):
      cand = m.group(1)
      if _looks_like_name(cand, phones, id_numbers) and any(
        h in line for h in ADDRESS_HINTS
      ):
        hints.append(cand)

  seen: set[str] = set()
  ordered: List[str] = []
  for n in hints:
    if n not in seen:
      seen.add(n)
      ordered.append(n)
  return ordered


def _strip_trailing_recipient_name(text: str, name_hints: List[str]) -> str:
  """
  仅去掉地址末尾逗号后的收货人姓名。
  保留（菜鸟驿站拒收）、【备注】、空格备注等门牌后的说明文字。
  """
  if not text:
    return ""

  out = text.strip()
  hint_set = {n for n in name_hints if n}

  for name in list(hint_set):
    esc = re.escape(name)
    m = re.match(rf"^(.*)[，,]\s*{esc}\s*[，,]?\s*$", out)
    if m and m.group(1).strip():
      out = m.group(1).rstrip("，, \t")

  m = re.match(r"^(.*)[，,]\s*([\u4e00-\u9fff·]{2,4})\s*[，,]?\s*$", out)
  if m:
    body, cand = m.group(1).rstrip(), m.group(2)
    if body and (cand in hint_set or _looks_like_name(cand, [], [])):
      if not _is_address_annotation(cand):
        out = body.rstrip("，, \t")

  return out.strip("，, \t")


def _is_address_annotation(token: str) -> bool:
  """逗号前短词若像备注/驿站说明，不当姓名删掉。"""
  if any(h in token for h in ("驿站", "拒收", "送货", "放门口", "备注", "勿放", "代收")):
    return True
  if any(h in token for h in ADDRESS_HINTS):
    return True
  return False


def _detail_from_raw(
  source: str,
  parts: AddressParts,
  name_hints: List[str],
) -> Optional[str]:
  """从原始串截取详细段，保留括号/方括号等备注。"""
  text = _strip_trailing_recipient_name(normalize_address_text(source), name_hints)
  if not text:
    return None

  remainder = text
  for prefix in (parts.province, parts.city, parts.district):
    if prefix and remainder.startswith(prefix):
      remainder = remainder[len(prefix) :]

  remainder = _strip_trailing_recipient_name(remainder, name_hints)
  remainder = remainder.strip("，, \t")
  if len(remainder) >= 4:
    return remainder
  return None


def _merge_address_detail(
  cpca_detail: Optional[str],
  raw_detail: Optional[str],
) -> Optional[str]:
  if not raw_detail:
    return cpca_detail
  if not cpca_detail:
    return raw_detail
  for marker in ("（", "(", "【", "["):
    if marker in raw_detail and marker not in cpca_detail:
      return raw_detail
  if len(raw_detail) > len(cpca_detail) + 1:
    return raw_detail
  return cpca_detail


def _clean_address_line(
  line: str, phones: List[str], id_numbers: List[str]
) -> str:
  out = line
  for label in (
    "姓名",
    "收货人",
    "收件人",
    "联系人",
    "手机",
    "电话",
    "身份证",
    "证件号码",
  ):
    out = re.sub(rf"{label}[:：\s]*", "", out)
  for p in phones:
    out = out.replace(p, "")
  for i in id_numbers:
    out = out.replace(i, "")
  out = re.sub(r"\s+", "", out)
  return out.strip()
