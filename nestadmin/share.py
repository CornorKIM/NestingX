"""보기 전용 공유용 발급 현황 엑셀.

OneDrive 등 공유 폴더에 NestKit_발급현황.xlsx 를 저장해 두면, 그 폴더를 '보기 가능'으로 공유받은 사람이
브라우저에서 확인한다. 연락처·요청 코드·서명 키·활성화 파일은 넣지 않는다.
남은 기간과 상태는 엑셀 수식(TODAY)이라 파일을 여는 날 기준으로 계산된다.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

from .service import KEY_NAME, documents_dir
from .store import AdminDB

FILE_NAME = "NestKit_발급현황.xlsx"
FOLDER_NAME = "NestKit 발급 현황"
SOON_DAYS = 30


class ShareError(Exception):
    pass


def default_share_dir() -> Path:
    """OneDrive 가 있으면 OneDrive\\NestKit 발급 현황, 없으면 문서\\NestKit 발급 현황."""
    for var in ("OneDriveCommercial", "OneDriveConsumer", "OneDrive"):
        base = os.environ.get(var)
        if base and Path(base).is_dir():
            return Path(base) / FOLDER_NAME
    return documents_dir() / FOLDER_NAME


def check_folder(folder: Path, data_dir: Path | None = None) -> None:
    """서명 키가 있는 폴더(또는 그 안쪽)·관리 데이터 폴더에는 저장하지 않는다 — 폴더째 공유되면 키가 샌다."""
    folder = Path(folder).resolve()
    for p in (folder, *folder.parents):
        if (p / KEY_NAME).exists():
            raise ShareError(f"서명 키가 있는 폴더라 공유 엑셀을 저장하지 않습니다: {p}\n다른 폴더를 고르세요.")
    if data_dir is not None and folder == Path(data_dir).resolve():
        raise ShareError("관리 데이터 폴더에는 공유 엑셀을 저장하지 않습니다. 다른 폴더를 고르세요.")


def _d(text: str | None):
    return date.fromisoformat(text) if text else None


def _dt(text: str | None):
    return datetime.fromisoformat(text) if text else None


def build_workbook(db: AdminDB):
    from openpyxl import Workbook
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="2563EB")

    def header(ws, names, widths):
        ws.append(names)
        for i, w in enumerate(widths, start=1):
            cell = ws.cell(row=1, column=i)
            cell.font, cell.fill = head_font, head_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"

    def date_format(ws, cols, fmt="yyyy-mm-dd"):
        for col in cols:
            for cell in ws[col][1:]:
                cell.number_format = fmt
                cell.alignment = Alignment(horizontal="center")

    wb = Workbook()

    # ---- PC별 현황
    ws = wb.active
    ws.title = "PC별 현황"
    header(ws, ["업체명", "컴퓨터 이름", "시작일", "만료일", "남은 기간(일)", "상태",
                "Fusion 만료일", "마지막 발급", "PC 등록일", "활성화 확인"], [18, 18, 12, 12, 13, 11, 13, 17, 12, 13])
    rows = db.all_pc_status()
    for i, r in enumerate(rows, start=2):
        ws.append([r["company"], r["computer"], _d(r["starts"]), _d(r["expires"]),
                   f'=IF(D{i}="","",D{i}-TODAY())',
                   f'=IF(D{i}="","미발급",IF(D{i}<TODAY(),"만료",IF(D{i}-TODAY()<={SOON_DAYS},"{SOON_DAYS}일 이내","사용 중")))',
                   _d(r["fusion_end"]), _dt(r["issued_at"]), _d((r["added"] or "")[:10] or None),
                   _d(r["activated"]) if r["activated"] else ("미확인" if r["expires"] else None)])
    date_format(ws, "CDGIJ")
    date_format(ws, "H", "yyyy-mm-dd hh:mm")
    for cell in ws["E"][1:] + ws["F"][1:]:
        cell.alignment = Alignment(horizontal="center")
    last = max(2, len(rows) + 1)
    ws.auto_filter.ref = f"A1:J{last}"
    red = PatternFill("solid", fgColor="FDE2E2")
    orange = PatternFill("solid", fgColor="FDF0D5")
    ws.conditional_formatting.add(f"A2:J{last}", FormulaRule(formula=['$F2="만료"'], fill=red))
    ws.conditional_formatting.add(f"A2:J{last}", FormulaRule(formula=[f'$F2="{SOON_DAYS}일 이내"'], fill=orange))

    # ---- 발급 기록
    hs = wb.create_sheet("발급 기록")
    header(hs, ["발급 일시", "업체명", "컴퓨터 이름", "시작일", "만료일", "활성화 확인", "라이선스 번호"],
           [17, 18, 18, 12, 12, 13, 34])
    for h in db.all_licenses():
        hs.append([_dt(h["created"]), h["company"], h["computer"], _d(h["starts"]), _d(h["expires"]),
                   _d(h["activated"]) if h["activated"] else "미확인", h["license_id"]])
    date_format(hs, "A", "yyyy-mm-dd hh:mm")
    date_format(hs, "DEF")
    hs.auto_filter.ref = f"A1:G{max(2, hs.max_row)}"

    # ---- 정보
    info = wb.create_sheet("정보")
    companies = {r["company"] for r in rows}
    pcs = [r for r in rows if r["pc_id"] is not None]
    for row in (["마지막 저장", datetime.now().replace(microsecond=0)],
                ["업체 수", len(companies)],
                ["PC 수", len(pcs)],
                ["발급 건수", hs.max_row - 1],
                [],
                ["안내", "남은 기간과 상태는 파일을 여는 날 기준으로 계산됩니다."],
                ["", f"상태: 사용 중 / {SOON_DAYS}일 이내 / 만료 / 미발급. 만료일 당일까지 사용 가능합니다."],
                ["", "활성화 확인: 고객이 알려 준 활성화 확인 코드로 확인한 날짜. '미확인'은 아직 코드를 받지 못한 것."],
                ["", "이 파일은 NestKit 라이선스 관리 프로그램이 자동으로 만듭니다. 고쳐도 다음 저장 때 덮어씁니다."]):
        info.append(row)
    info["B1"].number_format = "yyyy-mm-dd hh:mm"
    info.column_dimensions["A"].width = 14
    info.column_dimensions["B"].width = 70
    for r in range(1, 5):
        info.cell(row=r, column=1).font = Font(bold=True)
        info.cell(row=r, column=2).alignment = Alignment(horizontal="left")
    return wb


def export_sheet(db: AdminDB, folder, data_dir: Path | None = None) -> Path:
    folder = Path(folder)
    check_folder(folder, data_dir if data_dir is not None else db.path.parent)
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / FILE_NAME
    tmp = folder / (FILE_NAME + ".tmp")
    try:
        build_workbook(db).save(tmp)
        os.replace(tmp, out)
    except PermissionError:
        raise ShareError("공유 엑셀 파일이 열려 있어 저장하지 못했습니다. 이 PC에서 엑셀을 닫은 뒤 [지금 저장]을 누르세요.") from None
    except OSError as e:
        raise ShareError(f"공유 엑셀을 저장하지 못했습니다: {e}") from None
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return out
