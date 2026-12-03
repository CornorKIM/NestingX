"""NestKit 라이선스 관리 — 화면 (tkinter).

왼쪽: 업체 목록 / 오른쪽: 업체 정보 · PC(PC_Info.txt) · 활성화 파일 발급 · 발급 기록
데이터: 문서\\NestKit 라이선스 관리\\ (licenses.db, 서명 키, 발급\\<업체>\\*.nkey)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import service, share, webdata
from .store import AdminDB

FONT = ("맑은 고딕", 10)
FONT_B = ("맑은 고딕", 10, "bold")
FONT_TITLE = ("맑은 고딕", 12, "bold")
SOON_DAYS = 30

COMPANY_FORM = (
    ("name", "업체명 *"),
    ("contact", "담당자"),
    ("phone", "전화번호"),
    ("email", "이메일"),
    ("autodesk_account", "Autodesk 계정 (이메일)"),
    ("fusion_start", "Fusion 라이선스 시작일"),
    ("fusion_end", "Fusion 라이선스 만료일"),
)


def _left_text(expires: str | None) -> tuple[str, str]:
    """(표시 문자열, 태그)"""
    n = service.days_left(expires)
    if n is None:
        return "", ""
    if n < 0:
        return "만료", "expired"
    return f"{n}일", "soon" if n <= SOON_DAYS else ""


def _period(starts: str | None, expires: str | None) -> str:
    return f"{starts} ~ {expires}" if expires else "발급 안 함"


def open_in_explorer(path: Path) -> None:
    path = Path(path)
    if os.name != "nt":
        return
    if path.is_file():
        subprocess.Popen(["explorer", "/select,", str(path)])
    else:
        path.mkdir(parents=True, exist_ok=True)
        os.startfile(str(path))  # type: ignore[attr-defined]


def find_dev_key() -> Path | None:
    """소스에서 실행할 때: 저장소의 secrets\\nestkit_license.key"""
    if getattr(sys, "frozen", False):
        return None
    p = Path(__file__).resolve().parent.parent / "secrets" / service.KEY_NAME
    return p if p.is_file() else None


class CompanyDialog(tk.Toplevel):
    def __init__(self, master, title: str, values: dict | None = None) -> None:
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.result: dict | None = None
        values = values or {}
        body = ttk.Frame(self, padding=16)
        body.pack(fill="both", expand=True)
        self.vars: dict[str, tk.StringVar] = {}
        for r, (key, label) in enumerate(COMPANY_FORM):
            ttk.Label(body, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 10))
            var = tk.StringVar(value=values.get(key) or "")
            entry = ttk.Entry(body, textvariable=var, width=34)
            entry.grid(row=r, column=1, sticky="we", pady=3)
            if key in ("fusion_start", "fusion_end"):
                ttk.Label(body, text="예: 2026-12-31", foreground="#888").grid(row=r, column=2, sticky="w", padx=6)
            if r == 0:
                entry.focus_set()
            self.vars[key] = var
        r = len(COMPANY_FORM)
        ttk.Label(body, text="메모").grid(row=r, column=0, sticky="nw", pady=3)
        self.memo = tk.Text(body, width=34, height=4, font=FONT)
        self.memo.grid(row=r, column=1, columnspan=2, sticky="we", pady=3)
        self.memo.insert("1.0", values.get("memo") or "")
        buttons = ttk.Frame(body)
        buttons.grid(row=r + 1, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(buttons, text="저장", style="Accent.TButton", command=self._ok).pack(side="left", padx=4)
        ttk.Button(buttons, text="취소", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def _ok(self) -> None:
        self.result = {k: v.get().strip() for k, v in self.vars.items()}
        self.result["memo"] = self.memo.get("1.0", "end").strip()
        if not self.result["name"]:
            messagebox.showwarning("업체", "업체명을 입력하세요.", parent=self)
            return
        self.destroy()


class App:
    def __init__(self, root: tk.Tk, data_dir: Path | None = None, secret: bytes | None = None,
                 share_dir: Path | None = None) -> None:
        self.root = root
        self.data_dir = Path(data_dir) if data_dir else service.default_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db = AdminDB(self.data_dir / service.DB_NAME)
        self.secret = secret
        # 공유 엑셀 (보기 전용 공유용): 설정에 저장된 폴더 > 인자 > 기본(OneDrive\NestKit 발급 현황)
        saved = self.db.get_setting("share_dir")
        self.share_dir = Path(saved) if saved else Path(share_dir) if share_dir else share.default_share_dir()
        self.share_auto = tk.BooleanVar(value=self.db.get_setting("share_auto", "1") == "1")
        self.company_id: int | None = None
        self._shown: int | None = -1
        self.pc_rows: dict[str, dict] = {}
        self.last_file: Path | None = None
        root.title("NestKit 라이선스 관리")
        # 고해상도 배율(125%·150% 등)에 맞춰 창·칸 크기를 키운다
        self.k = max(1.0, root.winfo_fpixels("1i") / 96.0)
        w = min(int(1240 * self.k), int(root.winfo_screenwidth() * 0.94))
        h = min(int(800 * self.k), int(root.winfo_screenheight() * 0.80))
        x = max(0, (root.winfo_screenwidth() - w) // 2)
        root.geometry(f"{w}x{h}+{x}+{int(10 * self.k)}")  # 작업 표시줄에 가리지 않게 위쪽에
        root.minsize(int(980 * self.k * 0.8), int(620 * self.k * 0.8))
        self._style()
        self._build()
        if self.secret is None:
            self._load_key_quietly()
        self._update_key_label()
        self.refresh_companies()
        if self.share_auto.get() and not (self.share_dir / share.FILE_NAME).exists():
            self.export_share()  # 처음 한 번 만들어 둔다
        else:
            self._update_share_label()

    # ------------------------------------------------------------ 모양
    def _style(self) -> None:
        s = ttk.Style(self.root)
        if "vista" in s.theme_names():
            s.theme_use("vista")
        self.root.option_add("*Font", FONT)
        for name in ("TLabel", "TButton", "TCheckbutton", "TEntry", "TLabelframe.Label"):
            s.configure(name, font=FONT)
        s.configure("Treeview", font=FONT, rowheight=int(24 * self.k))
        s.configure("Treeview.Heading", font=FONT_B)
        s.configure("Title.TLabel", font=FONT_TITLE)
        s.configure("Muted.TLabel", foreground="#6b7480")
        s.configure("Bad.TLabel", foreground="#b91c1c")
        s.configure("Ok.TLabel", foreground="#15803d")
        s.configure("Accent.TButton", font=FONT_B)

    def _tree(self, parent, columns, height=8) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                            selectmode="browse")
        for key, label, width, anchor in columns:
            tree.heading(key, text=label)
            tree.column(key, width=int(width * self.k), minwidth=int(40 * self.k), anchor=anchor,
                        stretch=key == columns[0][0])
        bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        tree.tag_configure("expired", foreground="#b91c1c")
        tree.tag_configure("soon", foreground="#b45309")
        return tree

    # ------------------------------------------------------------ 화면 구성
    def _build(self) -> None:
        top = ttk.Frame(self.root, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="NestKit 라이선스 관리", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="   검색").pack(side="left")
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *a: self.refresh_companies())
        ttk.Entry(top, textvariable=self.search, width=24).pack(side="left", padx=6)
        ttk.Button(top, text="데이터 폴더", command=lambda: open_in_explorer(self.data_dir)).pack(side="right")
        ttk.Button(top, text="서명 키 불러오기", command=self.choose_key).pack(side="right", padx=6)
        self.key_label = ttk.Label(top, text="")
        self.key_label.pack(side="right", padx=6)

        # 아래: 공유 엑셀 (보기 전용 공유)
        bottom = ttk.Frame(self.root, padding=(12, 0, 12, 10))
        bottom.pack(side="bottom", fill="x")
        ttk.Label(bottom, text="공유 엑셀", font=FONT_B).pack(side="left")
        self.share_label = ttk.Label(bottom, text="", style="Muted.TLabel")
        self.share_label.pack(side="left", padx=8)
        ttk.Button(bottom, text="폴더 바꾸기", command=self.choose_share_dir).pack(side="right")
        ttk.Button(bottom, text="공유 폴더 열기", command=lambda: open_in_explorer(self.share_dir)).pack(side="right", padx=4)
        ttk.Button(bottom, text="지금 저장", command=lambda: self.export_share(manual=True)).pack(side="right")
        ttk.Checkbutton(bottom, text="바뀔 때마다 자동 저장", variable=self.share_auto,
                        command=self._save_share_auto).pack(side="right", padx=10)

        panes = ttk.PanedWindow(self.root, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=12, pady=(4, 8))

        # 왼쪽: 업체 목록
        left = ttk.Frame(panes, padding=(0, 0, 8, 0))
        panes.add(left, weight=5)
        bar = ttk.Frame(left)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="업체", style="Title.TLabel").pack(side="left")
        ttk.Button(bar, text="삭제", command=self.delete_company).pack(side="right")
        ttk.Button(bar, text="수정", command=self.edit_company).pack(side="right", padx=4)
        ttk.Button(bar, text="+ 업체 등록", style="Accent.TButton", command=self.add_company).pack(side="right")
        self.companies = self._tree(left, [
            ("name", "업체명", 130, "w"), ("phone", "전화번호", 105, "w"), ("fusion", "Fusion 만료", 88, "center"),
            ("nestkit", "NestKit 만료", 88, "center"), ("left", "남은 기간", 66, "center"), ("pcs", "PC", 36, "center")],
            height=20)
        self.companies.bind("<<TreeviewSelect>>", lambda e: self.on_company_select())
        self.companies.bind("<Double-1>", lambda e: self.edit_company())

        # 오른쪽
        right = ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(right, weight=6)

        info = ttk.LabelFrame(right, text="업체 정보", padding=(10, 6))
        info.pack(fill="x")
        self.info_labels: dict[str, ttk.Label] = {}
        fields = (("contact", "담당자"), ("phone", "전화번호"), ("email", "이메일"),
                  ("autodesk_account", "Autodesk 계정"), ("fusion", "Fusion 라이선스"), ("memo", "메모"))
        for i, (key, label) in enumerate(fields):
            r, c = divmod(i, 2)
            ttk.Label(info, text=label, style="Muted.TLabel").grid(row=r, column=c * 2, sticky="w", padx=(0, 8), pady=2)
            lab = ttk.Label(info, text="", wraplength=int(240 * self.k))
            lab.grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 24), pady=2)
            self.info_labels[key] = lab
        self.info_title = ttk.Label(info, text="업체를 선택하세요", style="Muted.TLabel")
        self.info_title.grid(row=3, column=0, columnspan=4, sticky="w", pady=(4, 0))

        pcs = ttk.LabelFrame(right, text="NestKit 사용 PC", padding=10)
        pcs.pack(fill="both", expand=True, pady=(10, 0))
        pbar = ttk.Frame(pcs)
        pbar.pack(fill="x", pady=(0, 6))
        ttk.Button(pbar, text="PC_Info.txt 가져오기", style="Accent.TButton", command=self.import_pc).pack(side="left")
        ttk.Button(pbar, text="PC 삭제", command=self.delete_pc).pack(side="left", padx=6)
        ttk.Button(pbar, text="활성화 확인 코드 입력", command=self.enter_confirm_code).pack(side="right")
        ttk.Label(pbar, text="구매자가 PC_Info_Request.bat 으로 만든 파일", style="Muted.TLabel").pack(side="left", padx=6)
        self.pcs = self._tree(pcs, [
            ("computer", "컴퓨터 이름", 150, "w"), ("added", "등록일", 90, "center"),
            ("period", "NestKit 사용 기간", 190, "center"), ("left", "남은 기간", 70, "center"),
            ("activated", "활성화", 90, "center")], height=3)
        self.pcs.bind("<<TreeviewSelect>>", lambda e: self.on_pc_select())

        issue = ttk.LabelFrame(right, text="활성화 파일 발급 (.nkey)", padding=10)
        issue.pack(fill="x", pady=(10, 0))
        self.target = ttk.Label(issue, text="PC를 선택하세요", style="Muted.TLabel")
        self.target.grid(row=0, column=0, columnspan=8, sticky="w", pady=(0, 6))
        ttk.Label(issue, text="시작일").grid(row=1, column=0, sticky="w")
        self.start = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(issue, textvariable=self.start, width=12).grid(row=1, column=1, padx=(6, 14))
        ttk.Label(issue, text="만료일").grid(row=1, column=2, sticky="w")
        self.expires = tk.StringVar(value=service.suggest_expiry(date.today().isoformat(), None, 365))
        ttk.Entry(issue, textvariable=self.expires, width=12).grid(row=1, column=3, padx=(6, 14))
        quick = ttk.Frame(issue)
        quick.grid(row=1, column=4, sticky="w")
        for days, label in ((30, "+30일"), (90, "+90일"), (180, "+180일"), (365, "+1년")):
            ttk.Button(quick, text=label, width=6, command=lambda d=days: self.quick_period(d)).pack(side="left", padx=1)
        self.cont = tk.BooleanVar(value=True)
        ttk.Checkbutton(issue, text="남은 기간에 이어서", variable=self.cont).grid(row=2, column=4, sticky="w", pady=(4, 0))
        ttk.Label(issue, text="날짜 형식: 2026-12-31 · 만료일 당일까지 사용 가능",
                  style="Muted.TLabel").grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))
        act = ttk.Frame(issue)
        act.grid(row=3, column=0, columnspan=8, sticky="we", pady=(10, 0))
        self.issue_btn = ttk.Button(act, text="활성화 파일 만들기", style="Accent.TButton", command=self.issue)
        self.issue_btn.pack(side="left")
        self.issue_note = ttk.Label(act, text="", style="Ok.TLabel")
        self.issue_note.pack(side="left", padx=10)
        self.open_btn = ttk.Button(act, text="폴더 열기", command=lambda: self.last_file and open_in_explorer(self.last_file))

        hist = ttk.LabelFrame(right, text="발급 기록", padding=10)
        hist.pack(fill="both", expand=True, pady=(10, 0))
        self.history = self._tree(hist, [
            ("file", "파일", 250, "w"), ("computer", "PC", 110, "w"),
            ("period", "사용 기간", 180, "center"), ("created", "발급 일시", 130, "center"),
            ("activated", "활성화", 90, "center")], height=3)
        self.history.bind("<Double-1>", lambda e: self.open_history_file())
        self.history_rows: dict[str, dict] = {}

    # ------------------------------------------------------------ 서명 키
    def _load_key_quietly(self) -> None:
        for path in (self.data_dir / service.KEY_NAME, find_dev_key()):
            if path and Path(path).is_file():
                try:
                    self.secret = service.load_signing_key(path)
                    return
                except ValueError:
                    continue

    def _update_key_label(self) -> None:
        if self.secret:
            self.key_label.configure(text="서명 키: 확인됨", style="Ok.TLabel")
        else:
            self.key_label.configure(text="서명 키 없음 — 발급하려면 불러오세요", style="Bad.TLabel")

    def choose_key(self) -> bool:
        path = filedialog.askopenfilename(parent=self.root, title="서명 키 파일 선택 (nestkit_license.key)",
                                          filetypes=[("서명 키", "*.key"), ("모든 파일", "*.*")])
        if not path:
            return False
        try:
            secret = service.load_signing_key(path)
        except ValueError as e:
            messagebox.showerror("서명 키", str(e), parent=self.root)
            return False
        dest = self.data_dir / service.KEY_NAME
        if Path(path).resolve() != dest.resolve():
            shutil.copy2(path, dest)
        self.secret = secret
        self._update_key_label()
        messagebox.showinfo("서명 키", f"서명 키를 확인했습니다.\n다음부터는 자동으로 불러옵니다.\n\n{dest}\n\n"
                            "이 파일이 밖으로 나가면 누구나 활성화 파일을 만들 수 있습니다. 따로 백업하고 공유하지 마세요.",
                            parent=self.root)
        return True

    # ------------------------------------------------------------ 업체
    def refresh_companies(self, select: int | None = None) -> None:
        keep = select if select is not None else self.company_id
        self.companies.delete(*self.companies.get_children())
        for c in self.db.list_companies(self.search.get() if hasattr(self, "search") else ""):
            left, tag = _left_text(c["nestkit_expires"])
            fusion_left, fusion_tag = _left_text(c["fusion_end"] or None)
            tags = (tag or fusion_tag,) if (tag or fusion_tag) else ()
            self.companies.insert("", "end", iid=str(c["id"]), tags=tags, values=(
                c["name"], c["phone"], c["fusion_end"], c["nestkit_expires"] or "", left, c["pc_count"]))
        if keep is not None and self.companies.exists(str(keep)):
            self.companies.selection_set(str(keep))
            self.companies.see(str(keep))
            self.company_id = keep
        else:
            self.company_id = None
        self.show_company()

    def on_company_select(self) -> None:
        sel = self.companies.selection()
        cid = int(sel[0]) if sel else None
        if cid == self.company_id and self._shown == cid:
            return  # 같은 업체를 다시 고른 것 — PC 선택을 유지
        self.company_id = cid
        self.show_company()

    def show_company(self) -> None:
        self._shown = self.company_id
        c = self.db.get_company(self.company_id) if self.company_id else None
        for key, lab in self.info_labels.items():
            if c is None:
                text = ""
            elif key == "fusion":
                text = f"{c['fusion_start']} ~ {c['fusion_end']}".strip() if (c["fusion_start"] or c["fusion_end"]) else ""
                left, _ = _left_text(c["fusion_end"] or None)
                text += f"  ({left} 남음)" if left and left != "만료" else ("  (만료)" if left == "만료" else "")
            else:
                text = c[key]
            lab.configure(text=text or "-")
        self.info_title.configure(text="" if c else "업체를 선택하세요")
        self.refresh_pcs()
        self.refresh_history()

    def add_company(self) -> None:
        dlg = CompanyDialog(self.root, "업체 등록")
        self.root.wait_window(dlg)
        if dlg.result:
            try:
                cid = self.db.add_company(**dlg.result)
            except ValueError as e:
                messagebox.showerror("업체 등록", str(e), parent=self.root)
                return
            self.search.set("")
            self.refresh_companies(select=cid)
            self.export_share()

    def edit_company(self) -> None:
        if not self.company_id:
            messagebox.showinfo("업체", "수정할 업체를 선택하세요.", parent=self.root)
            return
        dlg = CompanyDialog(self.root, "업체 수정", self.db.get_company(self.company_id))
        self.root.wait_window(dlg)
        if dlg.result:
            try:
                self.db.update_company(self.company_id, **dlg.result)
            except ValueError as e:
                messagebox.showerror("업체 수정", str(e), parent=self.root)
                return
            self.refresh_companies()
            self.export_share()

    def delete_company(self) -> None:
        if not self.company_id:
            return
        c = self.db.get_company(self.company_id)
        if not messagebox.askyesno("업체 삭제", f"'{c['name']}' 업체와 PC·발급 기록을 모두 지울까요?\n"
                                   "(이미 보낸 활성화 파일은 계속 동작합니다)", parent=self.root):
            return
        self.db.delete_company(self.company_id)
        self.company_id = None
        self.refresh_companies()
        self.export_share()

    # ------------------------------------------------------------ PC
    def refresh_pcs(self) -> None:
        self.pcs.delete(*self.pcs.get_children())
        self.pc_rows = {}
        if self.company_id:
            for p in self.db.list_pcs(self.company_id):
                left, tag = _left_text(p["expires"])
                iid = str(p["id"])
                self.pc_rows[iid] = p
                self.pcs.insert("", "end", iid=iid, tags=(tag,) if tag else (), values=(
                    p["computer"], p["added"][:10], _period(p["starts"], p["expires"]), left,
                    p["activated"] or ("미확인" if p["expires"] else "")))
            children = self.pcs.get_children()
            if len(children) == 1:
                self.pcs.selection_set(children[0])
        self.on_pc_select()

    def selected_pc(self) -> dict | None:
        sel = self.pcs.selection()
        return self.pc_rows.get(sel[0]) if sel else None

    def on_pc_select(self) -> None:
        pc = self.selected_pc()
        if pc is None:
            self.target.configure(text="PC를 선택하세요", style="Muted.TLabel")
            return
        current = f" · 현재 {pc['starts']} ~ {pc['expires']}" if pc["expires"] else " · 처음 발급"
        self.target.configure(text=f"대상 PC: {pc['computer']}{current}", style="TLabel")

    def import_pc(self, paths: list[str] | None = None) -> None:
        if not self.company_id:
            messagebox.showinfo("PC 가져오기", "먼저 왼쪽에서 업체를 선택하거나 등록하세요.", parent=self.root)
            return
        if paths is None:
            paths = list(filedialog.askopenfilenames(parent=self.root, title="PC_Info.txt 선택 (여러 개 가능)",
                                                     filetypes=[("PC 정보", "*.txt"), ("모든 파일", "*.*")]))
        added, errors, last = [], [], None
        for path in paths:
            try:
                pc_id, state = service.import_pc_info(self.db, self.company_id, path)
                pc = self.db.get_pc(pc_id)
                added.append(f"{pc['computer']} ({'새 PC' if state == 'new' else '이미 등록됨 · 이름 갱신'})")
                last = pc_id
            except (ValueError, OSError) as e:
                errors.append(f"{Path(path).name}: {e}")
        self.refresh_companies()
        if last is not None:
            self.export_share()
        if last is not None and self.pcs.exists(str(last)):
            self.pcs.selection_set(str(last))
            self.on_pc_select()
        if errors:
            messagebox.showerror("PC 가져오기", "\n".join(added + errors), parent=self.root)

    def delete_pc(self) -> None:
        pc = self.selected_pc()
        if pc is None:
            return
        if messagebox.askyesno("PC 삭제", f"'{pc['computer']}' PC와 발급 기록을 지울까요?\n"
                               "(이미 보낸 활성화 파일은 계속 동작합니다)", parent=self.root):
            self.db.delete_pc(pc["id"])
            self.refresh_companies()
            self.export_share()

    # ------------------------------------------------------------ 발급
    def quick_period(self, days: int) -> None:
        try:
            start = self.start.get().strip()
            date.fromisoformat(start)
        except ValueError:
            messagebox.showwarning("기간", "시작일을 2026-12-31 형식으로 입력하세요.", parent=self.root)
            return
        pc = self.selected_pc()
        current = pc["expires"] if pc else None
        self.expires.set(service.suggest_expiry(start, current, days, continue_from_current=self.cont.get()))

    def issue(self) -> Path | None:
        pc = self.selected_pc()
        if pc is None:
            messagebox.showinfo("발급", "활성화 파일을 만들 PC를 선택하세요.", parent=self.root)
            return None
        if self.secret is None and not self.choose_key():
            return None
        try:
            out = service.issue_access(self.db, self.secret, pc["id"], self.start.get(), self.expires.get(),
                                       self.data_dir / service.ISSUED_DIR)
        except (ValueError, OSError) as e:
            messagebox.showerror("발급", str(e), parent=self.root)
            return None
        self.last_file = out
        self.issue_note.configure(text=f"만들었습니다: {out.name}")
        self.open_btn.pack(side="left")
        pc_id = pc["id"]
        self.refresh_companies()
        if self.pcs.exists(str(pc_id)):
            self.pcs.selection_set(str(pc_id))
            self.on_pc_select()
        self.export_share()
        return out

    # ------------------------------------------------------------ 활성화 확인
    def enter_confirm_code(self, code: str | None = None) -> dict | None:
        """고객이 알려 준 활성화 확인 코드 입력 → 어느 업체·PC인지 찾아 활성화 날짜 기록."""
        if code is None:
            code = simpledialog.askstring("활성화 확인", "고객이 알려 준 활성화 확인 코드\n(예: 261118-K7QF-M2XA)",
                                          parent=self.root)
            if not code:
                return None
        try:
            row = service.confirm_activation(self.db, code)
        except ValueError as e:
            messagebox.showerror("활성화 확인", str(e), parent=self.root)
            return None
        self.search.set("")
        self.refresh_companies(select=row["company_id"])
        if self.pcs.exists(str(row["pc_id"])):
            self.pcs.selection_set(str(row["pc_id"]))
            self.on_pc_select()
        self.export_share()
        messagebox.showinfo("활성화 확인", f"{row['company']} · {row['computer']}\n"
                            f"활성화 확인: {row['activated']}\n사용 기간: {row['starts']} ~ {row['expires']}",
                            parent=self.root)
        return row

    # ------------------------------------------------------------ 공유 엑셀
    def _update_share_label(self, error: str | None = None, saved: bool = False) -> None:
        path = self.share_dir / share.FILE_NAME
        if error:
            self.share_label.configure(text=f"저장하지 못함 — {error.splitlines()[0]}", style="Bad.TLabel")
        elif saved:
            self.share_label.configure(text=f"{path}  ·  {date.today():%m-%d} {time.strftime('%H:%M')} 저장",
                                       style="Ok.TLabel")
        else:
            self.share_label.configure(text=str(path) + ("" if path.exists() else "  (아직 없음)"), style="Muted.TLabel")

    def export_share(self, manual: bool = False) -> Path | None:
        """발급 현황 엑셀을 공유 폴더에 저장. 자동 저장이 꺼져 있으면 [지금 저장]으로만."""
        if not manual and not self.share_auto.get():
            return None
        try:
            out = share.export_sheet(self.db, self.share_dir, data_dir=self.data_dir)
        except share.ShareError as e:
            self._update_share_label(error=str(e))
            if manual:
                messagebox.showerror("공유 엑셀", str(e), parent=self.root)
            return None
        self._update_share_label(saved=True)
        return out

    def _save_share_auto(self) -> None:
        self.db.set_setting("share_auto", "1" if self.share_auto.get() else "0")
        if self.share_auto.get():
            self.export_share()

    def choose_share_dir(self) -> None:
        path = filedialog.askdirectory(parent=self.root, title="공유 엑셀을 저장할 폴더 (OneDrive 안의 폴더 권장)",
                                       initialdir=str(self.share_dir if self.share_dir.exists() else self.share_dir.parent))
        if not path:
            return
        try:
            share.check_folder(Path(path), self.data_dir)
        except share.ShareError as e:
            messagebox.showerror("공유 엑셀", str(e), parent=self.root)
            return
        self.share_dir = Path(path)
        self.db.set_setting("share_dir", str(self.share_dir))
        self.export_share(manual=True)

    # ------------------------------------------------------------ 발급 기록
    def refresh_history(self) -> None:
        self.history.delete(*self.history.get_children())
        self.history_rows = {}
        if self.company_id:
            for h in self.db.list_licenses(self.company_id):
                iid = str(h["id"])
                self.history_rows[iid] = h
                self.history.insert("", "end", iid=iid, values=(
                    Path(h["file"]).name, h["computer"], f"{h['starts']} ~ {h['expires']}",
                    h["created"].replace("T", " ")[:16], h["activated"] or "미확인"))

    def open_history_file(self) -> None:
        sel = self.history.selection()
        if sel:
            open_in_explorer(Path(self.history_rows[sel[0]]["file"]))


def main() -> None:
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # 고해상도 화면에서 글자가 흐리지 않게
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    try:
        data = os.environ.get("NESTKIT_ADMIN_DATA")  # 시험용: 데이터 폴더 바꾸기
        shared = os.environ.get("NESTKIT_ADMIN_SHARE")  # 시험용: 공유 폴더 바꾸기
        # 데이터 폴더를 독점 — 사이트가 실행 중이면 열지 않고, 이 프로그램이 열려 있는 동안엔 사이트가 켜지지 않는다
        lock = webdata.DataLock(Path(data) if data else service.default_data_dir())
        try:
            lock.acquire()
        except RuntimeError:
            root.withdraw()
            messagebox.showwarning("NestKit 라이선스 관리",
                                   "관리 사이트(또는 다른 관리 프로그램)가 실행 중입니다 — 사이트에서 발급하세요.")
            root.destroy()
            return
        root._nestkit_lock = lock  # 창이 닫힐 때까지 잡고 있는다 (프로세스가 끝나면 풀림)
        App(root, data_dir=Path(data) if data else None, share_dir=Path(shared) if shared else None)
    except Exception as e:  # noqa: BLE001
        messagebox.showerror("NestKit 라이선스 관리", f"시작하지 못했습니다: {e}")
        raise
    root.mainloop()


if __name__ == "__main__":
    main()
