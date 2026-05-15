from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional


def _utc_now() -> str:
  return datetime.now(timezone.utc).isoformat()


@dataclass
class CustomerRecord:
  id: int
  name: Optional[str]
  phone: str
  id_number: Optional[str]
  province: Optional[str]
  city: Optional[str]
  district: Optional[str]
  address_detail: Optional[str]
  address: Optional[str]
  raw_text: Optional[str]
  created_at: str
  updated_at: str


class CustomerStore:
  def __init__(self, db_path: Path) -> None:
    self.db_path = db_path
    self.db_path.parent.mkdir(parents=True, exist_ok=True)
    self._init_schema()

  def _connect(self) -> sqlite3.Connection:
    conn = sqlite3.connect(self.db_path)
    conn.row_factory = sqlite3.Row
    return conn

  def _init_schema(self) -> None:
    with self._connect() as conn:
      conn.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          name TEXT,
          phone TEXT NOT NULL UNIQUE,
          id_number TEXT,
          province TEXT,
          city TEXT,
          district TEXT,
          address_detail TEXT,
          address TEXT,
          raw_text TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        )
        """
      )
      self._migrate_columns(conn)
      conn.commit()

  @staticmethod
  def _migrate_columns(conn: sqlite3.Connection) -> None:
    existing = {
      row[1] for row in conn.execute("PRAGMA table_info(customers)").fetchall()
    }
    for col in ("province", "city", "district", "address_detail"):
      if col not in existing:
        conn.execute(f"ALTER TABLE customers ADD COLUMN {col} TEXT")

  def upsert(
    self,
    phone: str,
    name: Optional[str] = None,
    id_number: Optional[str] = None,
    province: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    address_detail: Optional[str] = None,
    address: Optional[str] = None,
    raw_text: Optional[str] = None,
  ) -> CustomerRecord:
    now = _utc_now()
    with self._connect() as conn:
      existing = conn.execute(
        "SELECT id FROM customers WHERE phone = ?", (phone,)
      ).fetchone()
      if existing:
        conn.execute(
          """
          UPDATE customers
          SET name = COALESCE(?, name),
              id_number = COALESCE(?, id_number),
              province = COALESCE(?, province),
              city = COALESCE(?, city),
              district = COALESCE(?, district),
              address_detail = COALESCE(?, address_detail),
              address = COALESCE(?, address),
              raw_text = COALESCE(?, raw_text),
              updated_at = ?
          WHERE phone = ?
          """,
          (
            name,
            id_number,
            province,
            city,
            district,
            address_detail,
            address,
            raw_text,
            now,
            phone,
          ),
        )
      else:
        conn.execute(
          """
          INSERT INTO customers (
            name, phone, id_number, province, city, district, address_detail,
            address, raw_text, created_at, updated_at
          )
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
          """,
          (
            name,
            phone,
            id_number,
            province,
            city,
            district,
            address_detail,
            address,
            raw_text,
            now,
            now,
          ),
        )
      conn.commit()
    row = self.get_by_phone(phone)
    assert row is not None
    return row

  def get_by_phone(self, phone: str) -> Optional[CustomerRecord]:
    with self._connect() as conn:
      row = conn.execute(
        "SELECT * FROM customers WHERE phone = ?", (phone,)
      ).fetchone()
    return self._row_to_record(row) if row else None

  def list_recent(self, limit: int = 50) -> List[CustomerRecord]:
    with self._connect() as conn:
      rows = conn.execute(
        "SELECT * FROM customers ORDER BY updated_at DESC LIMIT ?",
        (limit,),
      ).fetchall()
    return [self._row_to_record(r) for r in rows]

  @staticmethod
  def _row_to_record(row: sqlite3.Row) -> CustomerRecord:
    keys = row.keys()
    return CustomerRecord(
      id=row["id"],
      name=row["name"],
      phone=row["phone"],
      id_number=row["id_number"],
      province=row["province"] if "province" in keys else None,
      city=row["city"] if "city" in keys else None,
      district=row["district"] if "district" in keys else None,
      address_detail=row["address_detail"] if "address_detail" in keys else None,
      address=row["address"],
      raw_text=row["raw_text"],
      created_at=row["created_at"],
      updated_at=row["updated_at"],
    )
