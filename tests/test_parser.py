from __future__ import annotations

import unittest

from parser.address_split import split_address
from parser.extract import parse_text


class TestAddressSplit(unittest.TestCase):
  def test_guangdong(self) -> None:
    p = split_address("广东省深圳市南山区科技园南路1号")
    self.assertEqual(p.province, "广东省")
    self.assertEqual(p.city, "深圳市")
    self.assertEqual(p.district, "南山区")
    self.assertEqual(p.address_detail, "科技园南路1号")

  def test_beijing(self) -> None:
    p = split_address("北京市朝阳区建国路88号")
    self.assertEqual(p.province, "北京市")
    self.assertEqual(p.city, "北京市")
    self.assertEqual(p.district, "朝阳区")
    self.assertIn("建国路", p.address_detail or "")

  def test_detail_without_prefix(self) -> None:
    p = split_address("广东省深圳市南山区科技园南路1号")
    detail = p.address_detail or ""
    self.assertNotIn("广东省", detail)
    self.assertNotIn("深圳市", detail)
    self.assertNotIn("南山区", detail)


class TestParseText(unittest.TestCase):
  def test_labeled_block(self) -> None:
    text = """收货人：张三
手机号码：13800138000
地址：广东省深圳市南山区科技园南路1号"""
    r = parse_text(text)
    self.assertEqual(r.name, "张三")
    self.assertEqual(r.phone, "13800138000")
    self.assertEqual(r.province, "广东省")
    self.assertEqual(r.city, "深圳市")
    self.assertEqual(r.district, "南山区")
    self.assertIn("科技园", r.address_detail or "")

  def test_inline(self) -> None:
    text = "李四 13912345678 浙江省杭州市西湖区文三路100号"
    r = parse_text(text)
    self.assertEqual(r.phone, "13912345678")
    self.assertEqual(r.province, "浙江省")
    self.assertEqual(r.city, "杭州市")
    self.assertEqual(r.district, "西湖区")

  def test_name_stripped_from_detail(self) -> None:
    text = """收货人：刘旻睿
手机：13800138000
上海市静安区共和新路1453弄3号1103室，刘旻睿，"""
    r = parse_text(text)
    self.assertEqual(r.name, "刘旻睿")
    detail = r.address_detail or ""
    self.assertNotIn("刘旻睿", detail)
    self.assertIn("共和新路", detail)
    self.assertIn("1103", detail)

  def test_shanghai_duplicate_and_parenthesis(self) -> None:
    text = "上海上海市静安区共和新路1453弄3号1103室（菜鸟驿站拒收）,刘旻睿，"
    r = parse_text(text)
    self.assertEqual(r.province, "上海市")
    self.assertEqual(r.district, "静安区")
    detail = r.address_detail or ""
    self.assertIn("（菜鸟驿站拒收）", detail)
    self.assertNotIn("刘旻睿", detail)
    self.assertNotIn("上海市上海市", r.address or "")

  def test_bracket_and_space_notes_kept(self) -> None:
    text = "上海市静安区共和新路1453弄3号1103室【勿放驿站】 送货上门，刘旻睿"
    r = parse_text(text)
    detail = r.address_detail or ""
    self.assertIn("【勿放驿站】", detail)
    self.assertIn("送货上门", detail)
    self.assertNotIn("刘旻睿", detail)


if __name__ == "__main__":
  unittest.main()
