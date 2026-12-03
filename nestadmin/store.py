"""업체·PC·발급 기록 저장 (SQLite 파일 하나)."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

COMPANY_FIELDS = ("name", "contact", "phone", "email", "autodesk_account", "fusion_start", "fusion_end", "memo")
DATE_FIELDS = ("fusion_start", "fusion_end")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    contact TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    autodesk_account TEXT NOT NULL DEFAULT '',
    fusion_start TEXT NOT NULL DEFAULT '',
    fusion_end TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pcs (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    code TEXT NOT NULL UNIQUE,
    computer TEXT NOT NULL DEFAULT '',
    added TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS licenses (
    id INTEGER PRIMARY KEY,
    license_id TEXT NOT NULL,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    pc_id INTEGER NOT NULL REFERENCES pcs(id) ON DELETE CASCADE,
    starts TEXT NOT NULL,
    expires TEXT NOT NULL,
    file TEXT NOT NULL,
    created TEXT NOT NULL,
    activated TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def check_date(value: str, label: str) -> str:
    value = (value or "").strip()
    if value:
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError(f"{label}: 날짜는 2026-12-31 형식으로 입력하세요") from None
    return value


_LABELS = {"fusion_start": "Fusion 라이선스 시작일", "fusion_end": "Fusion 라이선스 만료일"}


class AdminDB:
    def __init__(self, path, check_same_thread: bool = True) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 관리 사이트는 여러 스레드가 잠금 아래에서 한 연결을 나눠 쓴다 (check_same_thread=False)
        self.con = sqlite3.connect(self.path, check_same_thread=check_same_thread)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.execute("PRAGMA busy_timeout = 5000")
        self.con.executescript(_SCHEMA)
        self._migrate()
        self.con.commit()

    def _migrate(self) -> None:
        """예전 버전 DB에 새 칸 추가."""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(licenses)")}
        if "activated" not in cols:
            self.con.execute("ALTER TABLE licenses ADD COLUMN activated TEXT")

    def close(self) -> None:
        self.con.close()

    # -- 업체 --------------------------------------------------------------
    def _clean(self, fields: dict) -> dict:
        out = {}
        for k, v in fields.items():
            if k not in COMPANY_FIELDS:
                raise KeyError(k)
            v = "" if v is None else str(v).strip()
            if k in DATE_FIELDS:
                v = check_date(v, _LABELS[k])
            out[k] = v
        if "name" in out and not out["name"]:
            raise ValueError("업체명을 입력하세요")
        return out

    def add_company(self, **fields) -> int:
        data = self._clean({"name": fields.pop("name", ""), **fields})
        try:
            cur = self.con.execute(
                f"INSERT INTO companies ({', '.join(data)}, created) VALUES ({', '.join('?' * len(data))}, ?)",
                (*data.values(), _now()))
        except sqlite3.IntegrityError:
            raise ValueError(f"이미 등록된 업체명입니다: {data['name']}") from None
        self.con.commit()
        return cur.lastrowid

    def update_company(self, company_id: int, **fields) -> None:
        data = self._clean(fields)
        if not data:
            return
        try:
            self.con.execute(f"UPDATE companies SET {', '.join(k + ' = ?' for k in data)} WHERE id = ?",
                             (*data.values(), company_id))
        except sqlite3.IntegrityError:
            raise ValueError(f"이미 등록된 업체명입니다: {data.get('name')}") from None
        self.con.commit()

    def delete_company(self, company_id: int) -> None:
        self.con.execute("DELETE FROM companies WHERE id = ?", (company_id,))
        self.con.commit()

    def get_company(self, company_id: int) -> dict | None:
        row = self.con.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        return dict(row) if row else None

    def list_companies(self, search: str = "") -> list[dict]:
        """업체 목록 + PC 수 + NestKit 만료일(PC별 최신 발급 중 가장 늦은 날)."""
        q = f"%{search.strip()}%"
        rows = self.con.execute("""
            SELECT c.*,
                   (SELECT COUNT(*) FROM pcs p WHERE p.company_id = c.id) AS pc_count,
                   (SELECT MAX(l.expires) FROM licenses l WHERE l.company_id = c.id) AS nestkit_expires
            FROM companies c
            WHERE c.name LIKE ? OR c.phone LIKE ? OR c.contact LIKE ? OR c.email LIKE ?
               OR c.autodesk_account LIKE ?
               OR EXISTS (SELECT 1 FROM pcs p WHERE p.company_id = c.id AND p.computer LIKE ?)
            ORDER BY c.name
        """, (q, q, q, q, q, q)).fetchall()
        return [dict(r) for r in rows]

    # -- PC ----------------------------------------------------------------
    def add_pc(self, company_id: int, code: str, computer: str) -> tuple[int, str]:
        """('new'|'updated'). 다른 업체에 이미 있는 PC면 ValueError."""
        row = self.con.execute(
            "SELECT p.id, p.company_id, c.name FROM pcs p JOIN companies c ON c.id = p.company_id WHERE p.code = ?",
            (code,)).fetchone()
        if row:
            if row["company_id"] != company_id:
                raise ValueError(f"이 PC는 이미 다른 업체에 등록되어 있습니다: {row['name']}")
            self.con.execute("UPDATE pcs SET computer = ? WHERE id = ?", (computer, row["id"]))
            self.con.commit()
            return row["id"], "updated"
        cur = self.con.execute("INSERT INTO pcs (company_id, code, computer, added) VALUES (?, ?, ?, ?)",
                               (company_id, code, computer, _now()))
        self.con.commit()
        return cur.lastrowid, "new"

    def get_pc(self, pc_id: int) -> dict | None:
        row = self.con.execute(
            "SELECT p.*, c.name AS company FROM pcs p JOIN companies c ON c.id = p.company_id WHERE p.id = ?",
            (pc_id,)).fetchone()
        return dict(row) if row else None

    def delete_pc(self, pc_id: int) -> None:
        self.con.execute("DELETE FROM pcs WHERE id = ?", (pc_id,))
        self.con.commit()

    def list_pcs(self, company_id: int) -> list[dict]:
        """PC 목록 + 가장 최근에 발급한 기간."""
        rows = self.con.execute("""
            SELECT p.*,
                   (SELECT l.starts FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS starts,
                   (SELECT l.expires FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS expires,
                   (SELECT l.activated FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS activated,
                   (SELECT COUNT(*) FROM licenses l WHERE l.pc_id = p.id) AS issued_count
            FROM pcs p WHERE p.company_id = ? ORDER BY p.id
        """, (company_id,)).fetchall()
        return [dict(r) for r in rows]

    # -- 발급 기록 ----------------------------------------------------------
    def add_license(self, license_id: str, company_id: int, pc_id: int, starts: str, expires: str,
                    file: str) -> int:
        cur = self.con.execute(
            "INSERT INTO licenses (license_id, company_id, pc_id, starts, expires, file, created) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", (license_id, company_id, pc_id, starts, expires, file, _now()))
        self.con.commit()
        return cur.lastrowid

    # -- 설정 --------------------------------------------------------------
    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self.con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.con.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                         "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))
        self.con.commit()

    # -- 공유 현황용 ---------------------------------------------------------
    def all_pc_status(self) -> list[dict]:
        """업체별 PC와 가장 최근 발급 기간 (PC 없는 업체도 한 줄)."""
        rows = self.con.execute("""
            SELECT c.name AS company, c.fusion_end, p.id AS pc_id, p.computer, p.added,
                   (SELECT l.starts FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS starts,
                   (SELECT l.expires FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS expires,
                   (SELECT l.created FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS issued_at,
                   (SELECT l.activated FROM licenses l WHERE l.pc_id = p.id ORDER BY l.id DESC LIMIT 1) AS activated
            FROM companies c LEFT JOIN pcs p ON p.company_id = c.id
            ORDER BY c.name, p.id
        """).fetchall()
        return [dict(r) for r in rows]

    def all_licenses(self) -> list[dict]:
        rows = self.con.execute("""
            SELECT l.*, p.computer, c.name AS company FROM licenses l
            JOIN pcs p ON p.id = l.pc_id JOIN companies c ON c.id = l.company_id
            ORDER BY l.id DESC
        """).fetchall()
        return [dict(r) for r in rows]

    def licenses_for_matching(self) -> list[dict]:
        """활성화 확인 코드 대조용: 발급 기록 + 그 PC의 요청 코드."""
        rows = self.con.execute("""
            SELECT l.id, l.license_id, l.company_id, l.pc_id, l.starts, l.expires, l.activated,
                   p.code AS pc_code, p.computer, c.name AS company
            FROM licenses l JOIN pcs p ON p.id = l.pc_id JOIN companies c ON c.id = l.company_id
            ORDER BY l.id DESC
        """).fetchall()
        return [dict(r) for r in rows]

    def set_activated(self, license_row_id: int, day: str) -> None:
        """처음 확인된 날을 남긴다 (더 이른 날이 들어오면 그날로)."""
        self.con.execute("UPDATE licenses SET activated = ? WHERE id = ? AND (activated IS NULL OR activated > ?)",
                         (day, license_row_id, day))
        self.con.commit()

    def get_license(self, license_row_id: int) -> dict | None:
        row = self.con.execute("SELECT * FROM licenses WHERE id = ?", (license_row_id,)).fetchone()
        return dict(row) if row else None

    def list_licenses(self, company_id: int) -> list[dict]:
        rows = self.con.execute("""
            SELECT l.*, p.computer FROM licenses l JOIN pcs p ON p.id = l.pc_id
            WHERE l.company_id = ? ORDER BY l.id DESC
        """, (company_id,)).fetchall()
        return [dict(r) for r in rows]
