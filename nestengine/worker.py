"""엔진 작업 프로세스 — 표준입출력 JSON 줄 프로토콜.

실행: python -m nestengine.worker
  부모 → 자식: 첫 줄 = nest() 입력 JSON, 이후 "stop" 줄이면 중지. stdin이 닫혀도 중지.
  자식 → 부모: {"type": "progress"|"final", "result": {...}} 또는 {"type": "error", "errors": [...]}

multiprocessing 대신 이 방식을 쓰는 이유: Fusion에 내장된 Python에서는 spawn이
Fusion.exe 자체를 다시 띄울 수 있다. 같은 프로토콜의 실행 파일로 엔진을 교체할 수도 있다.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

from .io_json import NestInputError

_PKG_PARENT = str(Path(__file__).resolve().parent.parent)


# ---------------------------------------------------------------- 자식 쪽


class _StdinLines:
    """stdin(파이프)을 줄 단위로 읽는다 — TextIOWrapper의 미리 읽기 없이 os.read로.

    Windows에서는 파이프에 '걸려 있는' 동기 읽기가 있으면 다른 스레드의 CreateProcess(동시 평가
    프로세스 풀 생성)가 그 읽기가 끝날 때까지 멈춘다. 그래서 명령을 기다릴 때는 PeekNamedPipe로
    읽을 것이 있을 때만 읽는다 (wait=False).
    """

    def __init__(self) -> None:
        self.fd = sys.stdin.fileno()
        self.buf = b""
        self.eof = False
        self.handle = None
        if sys.platform == "win32":
            try:
                import msvcrt

                self.handle = msvcrt.get_osfhandle(self.fd)
            except OSError:
                self.handle = None

    def _available(self) -> int | None:
        """읽을 수 있는 바이트 수 (파이프가 아니면 None = 그냥 읽기). 닫혔으면 -1."""
        if self.handle is None:
            return None
        import _winapi

        try:
            navail, _ = _winapi.PeekNamedPipe(self.handle, 0)
        except BrokenPipeError:
            return -1
        except OSError:
            self.handle = None  # 파이프가 아님(파일·콘솔) — 그냥 읽는다
            return None
        return navail

    def readline(self, wait: bool = True) -> str | None:
        """한 줄 (끝의 줄바꿈 제외). wait=False면 완성된 줄이 없을 때 None. EOF면 ''."""
        while b"\n" not in self.buf:
            if self.eof:
                line, self.buf = self.buf, b""
                return line.decode("utf-8", "replace")
            n = self._available()
            if n == -1:
                self.eof = True
                continue
            if n == 0:
                if not wait:
                    return None
                time.sleep(0.02)
                continue
            chunk = os.read(self.fd, n if n else 65536)
            if not chunk:
                self.eof = True
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", "replace").rstrip("\r")


def main() -> None:
    from .engine import nest

    out_lock = threading.Lock()

    def emit(obj: dict) -> None:
        with out_lock:
            sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")
            sys.stdout.flush()

    reader = _StdinLines()
    line = reader.readline()
    try:
        data = json.loads(line)
    except json.JSONDecodeError as e:
        emit({"type": "error", "errors": [f"입력 JSON 오류: {e}"]})
        return

    stop = threading.Event()

    def read_commands() -> None:
        while not stop.is_set():
            cmd = reader.readline(wait=False)
            if cmd is None:
                time.sleep(0.05)
                continue
            if cmd == "" and reader.eof:
                break
            if cmd.strip() == "stop":
                stop.set()
        stop.set()  # 부모가 stdin을 닫음(또는 종료) → 중지

    threading.Thread(target=read_commands, daemon=True).start()
    try:
        result = nest(
            data,
            progress_cb=lambda d: emit({"type": "progress", "result": d}),
            should_stop=stop.is_set,
            stage_cb=lambda d: emit({"type": "stage", **d}),
        )
        emit({"type": "final", "result": result})
    except NestInputError as e:
        emit({"type": "error", "errors": e.errors})
    except Exception as e:  # noqa: BLE001 — 프로세스 경계: 원문 전달
        emit({"type": "error", "errors": [f"internal:{e!r}"]})


# ---------------------------------------------------------------- 부모 쪽


class SubprocessEngine:
    """EngineProcess와 같은 인터페이스로 작업 프로세스를 실행·감시한다."""

    def __init__(
        self,
        python_exe: str | None = None,
        module: str = "nestengine.worker",
        extra_paths: list[str] | None = None,
    ) -> None:
        self.python_exe = python_exe or sys.executable
        self.module = module
        self.extra_paths = list(extra_paths or [])
        self._proc: subprocess.Popen | None = None
        self._q: queue.Queue = queue.Queue()
        self._stderr: deque[str] = deque(maxlen=30)
        self._final: dict | None = None
        self._last_progress: dict | None = None
        self.stage: dict | None = None  # 마지막 계산 단계 {"stage", "done", "total"} (진행 막대용)
        self._errors: list[str] | None = None
        self._eof = False

    def start(self, data: dict) -> None:
        env = os.environ.copy()
        paths = self.extra_paths + [_PKG_PARENT]
        if env.get("PYTHONPATH"):
            paths.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(paths)
        env["PYTHONIOENCODING"] = "utf-8"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._proc = subprocess.Popen(
            [self.python_exe, "-u", "-m", self.module],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=env, creationflags=flags, text=True, encoding="utf-8", errors="replace",
        )
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        self._send(json.dumps(data, ensure_ascii=True))

    def _send(self, line: str) -> None:
        try:
            assert self._proc is not None and self._proc.stdin is not None
            self._proc.stdin.write(line + "\n")
            self._proc.stdin.flush()
        except (OSError, ValueError):
            pass  # 이미 종료된 프로세스

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        for line in self._proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                self._q.put(json.loads(line))
            except json.JSONDecodeError:
                self._stderr.append(line)
        self._q.put(None)  # EOF

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        for line in self._proc.stderr:
            self._stderr.append(line.rstrip())

    def _drain(self, timeout: float = 0.0) -> None:
        while True:
            try:
                msg = self._q.get(timeout=timeout)
            except queue.Empty:
                break
            timeout = 0.0
            if msg is None:
                self._eof = True
                break
            kind = msg.get("type")
            if kind == "stage":
                self.stage = {k: msg.get(k) for k in ("stage", "done", "total")}
            elif kind == "progress":
                self._last_progress = msg["result"]
            elif kind == "final":
                self._final = msg["result"]
            elif kind == "error":
                self._errors = list(msg.get("errors") or ["알 수 없는 엔진 오류"])
        if self._errors is None and self._eof and self._final is None:
            tail = " / ".join(list(self._stderr)[-5:]) or "출력 없음"
            self._errors = [f"엔진 프로세스가 결과 없이 종료되었습니다: {tail}"]
        if self._errors is not None:
            raise NestInputError(self._errors)

    def poll(self) -> dict | None:
        """새 진행/최종 결과 dict 또는 None. 엔진 오류는 NestInputError로 올린다."""
        before = (self._last_progress, self._final)
        self._drain()
        if self._final is not None and self._final is not before[1]:
            return self._final
        if self._last_progress is not None and self._last_progress is not before[0]:
            return self._last_progress
        return None

    def stop(self) -> dict:
        """중지 요청 후 최종(최량) 결과 반환."""
        try:
            if self._final is None:
                self._send("stop")
                deadline = time.monotonic() + 2.0
                while self._final is None and not self._eof and time.monotonic() < deadline:
                    self._drain(timeout=0.1)
        finally:
            self._shutdown()
        if self._final is not None:
            return self._final
        if self._last_progress is not None:
            return self._last_progress
        raise RuntimeError("엔진이 결과를 반환하지 못했습니다")

    def _shutdown(self) -> None:
        if self._proc is None:
            return
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=1.0)

    @property
    def final_result(self) -> dict | None:
        return self._final

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None


if __name__ == "__main__":
    main()
