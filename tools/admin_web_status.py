"""관리 사이트 자동 업데이트 결과를 update.json 에 남긴다 (사이트 화면 위쪽에 표시).

사용 (admin_web_service.cmd 가 부름): python tools\\admin_web_status.py <update.json> <1|0> <이유>
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def write(path: Path, ok: bool, reason: str, commit: str, now: datetime | None = None) -> None:
    data = {"ok": ok, "at": (now or datetime.now()).strftime("%Y-%m-%d %H:%M"), "commit": commit, "reason": reason}
    Path(path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str]) -> int:
    path, ok, reason = Path(argv[0]), argv[1] == "1", " ".join(argv[2:])
    root = Path(__file__).resolve().parent.parent
    commit = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    write(path, ok, reason, commit)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
