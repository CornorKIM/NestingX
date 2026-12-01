"""엔진 오케스트레이션 — nest() 동기 실행과 EngineProcess(별도 프로세스) 래퍼."""

from __future__ import annotations

import json
import logging
import multiprocessing as mp
import dataclasses
import os
import pickle
import tempfile
import threading
import time
from typing import Callable

from .ga import run_ga
from .geometry import rotate_deg
from .io_json import NestInputError, parse_input, result_to_dict
from .model import NestResult
from .nfp import NfpCache, ifp_rect
from .offset import _coarse_hole, _coarse_outer, prepare_part
from .pattern import pattern_layout
from .placement import PlacementOutcome, _rotated_comp, auto_rotations_of, place_all


class _StopNesting(Exception):
    pass


def _prefer_pattern(pattern: PlacementOutcome | None, other: PlacementOutcome, sheet_width: float = 0.0) -> bool:
    """엔진 우선순위 ① 원판 한 장에 최대한 많이 → ② 규칙적 배열 → ③ 잔재.

    열 무늬 배치(규칙적)가 ①(미배치·원판 장수·마지막 원판에 남는 양)에서 같거나 나으면 고른다 —
    잔재(③)가 조금 덜 남더라도 반듯한 배열이 먼저다.
    """
    if pattern is None:
        return False
    return pattern.fitness[:4] <= other.fitness[:4]


# ---------------------------------------------------------------------------
# GA 개체 동시 평가 (A3) — 파트가 많을수록 배치 한 번이 비싸므로 한 세대를 여러 프로세스에 나눈다
# ---------------------------------------------------------------------------

PARALLEL_MIN_INSTANCES = 8    # 이보다 적으면 프로세스를 띄우는 비용이 더 크다
MAX_WORKERS = 8
POOL_GRACE_S = 3.0   # 기한이 지나도 동시 평가가 안 끝나면 이만큼 더 기다린 뒤 지금까지의 최선으로 끝낸다

_W: dict = {}


def worker_count(n_instances: int, population: int) -> int:
    """동시 평가 프로세스 수 (0 = 이 프로세스에서 차례로). 환경변수 NESTKIT_WORKERS로 고정 가능."""
    env = os.environ.get("NESTKIT_WORKERS", "").strip()
    if env:
        try:
            n = int(env)
        except ValueError:
            n = 0
    elif n_instances < PARALLEL_MIN_INSTANCES:
        return 0
    else:
        n = min(MAX_WORKERS, (os.cpu_count() or 1) - 2)   # Fusion 화면이 버벅이지 않게 두 개는 남긴다
    n = min(n, population)
    return n if n >= 2 else 0


def _pool_init(instances, sheets, config, priority_of, deadline_wall) -> None:
    _W.update(instances=instances, sheets=sheets, config=config, priority_of=priority_of,
              has_priority=len(set(priority_of)) > 1, deadline=deadline_wall, cache=NfpCache())


def _pool_nfp(item):
    """미리 계산: (캐시 열쇠, 고정 외곽, 움직이는 외곽) → (열쇠, NFP)."""
    from .nfp import nfp
    key, fixed, moving = item
    return key, nfp(fixed, moving)


def _pool_eval(item) -> PlacementOutcome:
    order, rotations, cache_path = item
    if cache_path and _W.get("cache_path") != cache_path:  # 부모가 모은 NFP를 한 번 불러와 나눠 쓴다
        try:
            with open(cache_path, "rb") as f:
                _W["cache"]._store.update(pickle.load(f))
        except OSError:
            pass
        _W["cache_path"] = cache_path
    if _W["has_priority"]:
        order = sorted(order, key=lambda i: _W["priority_of"][i])
    deadline = _W["deadline"]
    return place_all(_W["instances"], order, rotations, _W["sheets"], _W["config"], _W["cache"],
                     should_stop=lambda: time.time() >= deadline)


def _open_pool(n: int, instances, sheets, config, priority_of, deadline: float):
    """deadline은 이 프로세스의 time.monotonic() 기준 — 다른 프로세스용으로 벽시계 시각으로 바꿔 넘긴다."""
    try:
        ctx = mp.get_context("spawn")
        wall = time.time() + (deadline - time.monotonic())
        return ctx.Pool(n, initializer=_pool_init, initargs=(instances, sheets, config, priority_of, wall))
    except Exception:  # noqa: BLE001 — 프로세스를 못 띄우면 차례로 평가
        logging.getLogger("nestkit").exception("동시 평가 프로세스를 만들지 못함")
        return None


class _LazyPool:
    """풀을 백그라운드 스레드에서 만든다 — Windows에서 프로세스를 띄우는 데 수 초가 걸려도
    기준선 계산·진행 보고·중지가 막히지 않게. 준비되기 전에는 ready()가 None."""

    def __init__(self, n: int, *args) -> None:
        self._pool = None
        self._closed = False
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._open, args=(n, *args), name="NestKitPool")
        self._thread.start()

    def _open(self, n: int, *args) -> None:
        pool = _open_pool(n, *args)
        with self._lock:
            if not self._closed:
                self._pool = pool
                return
        if pool is not None:  # 이미 끝났으면 바로 정리
            pool.terminate()
            pool.join()

    def ready(self):
        with self._lock:
            return self._pool

    def close(self) -> None:
        with self._lock:
            self._closed = True
            pool, self._pool = self._pool, None
        if pool is not None:
            pool.terminate()
            pool.join()


def _to_dict(generation: int, outcome: PlacementOutcome) -> dict:
    return result_to_dict(
        NestResult(generation, outcome.utilization, outcome.placements, outcome.unplaced,
                   outcome.used_utilization)
    )


PRECOMPUTE_MAX_TASKS = 8000  # 모양 쌍 × 상대 회전이 이보다 많으면 미리 계산하지 않고 필요할 때 계산


def _precompute_nfps(preps, cache: NfpCache, pool=None, should_stop=None, on_progress=None) -> int:
    """모양 쌍 × '자동' 회전 상대각의 NFP를 미리 계산해 cache에 넣는다 (같은 모양은 한 번만).

    pool(_LazyPool)이 준비되면 여러 프로세스로 나누고, 준비 전에는 이 프로세스에서 하나씩.
    첫 배치·GA가 쓰는 NFP가 미리 차 있으면 배치 한 번이 수십 초에서 1~2초로 준다.
    """
    reps = {}
    for pr in preps:
        reps.setdefault(pr.shape or pr.part.id, pr)
    tasks = []
    for a in reps.values():
        ra = auto_rotations_of(a.part)
        for b in reps.values():
            if a.part.group != b.part.group:
                continue
            rb = auto_rotations_of(b.part)
            for rel in sorted({round((y - x) % 360.0, 6) for x in ra for y in rb}):
                key = ("nfp", a.shape or a.part.id, b.shape or b.part.id, rel)
                if key not in cache._store:
                    tasks.append((key, list(a.comp_outer), _rotated_comp(b, rel)))
    total = len(tasks)
    if not total or total > PRECOMPUTE_MAX_TASKS:
        return 0
    stop = should_stop or (lambda: False)
    report = on_progress or (lambda d, t: None)
    done = 0
    from .nfp import nfp
    while tasks and (pool is None or pool.ready() is None):
        if stop():
            return done
        key, fixed, moving = tasks.pop()
        cache.put(key, nfp(fixed, moving))
        done += 1
        report(done, total)
    if tasks:
        for key, rings in pool.ready().imap_unordered(_pool_nfp, tasks, chunksize=4):
            cache.put(key, rings)
            done += 1
            if done % 10 == 0 or done == total:
                report(done, total)
            if stop():
                break
    return done


QUICK_STEPS = (2.0, 4.0, 8.0)  # mm — 빠른 첫 결과용 거친 모양
QUICK_TARGET = 12


def _quick_preps(instances):
    """빠른 첫 결과용: 계산용 외곽을 더 거칠게(바깥으로만), 구멍은 안쪽으로만 — 결과는 그대로 유효(겹침 없음)."""
    out, made = [], {}
    for pr in instances:
        key = id(pr)
        if key not in made:
            made[key] = dataclasses.replace(
                pr,
                comp_outer=_coarse_outer(list(pr.comp_outer), QUICK_STEPS, QUICK_TARGET, QUICK_TARGET),
                comp_holes=tuple(_coarse_hole(list(h), QUICK_STEPS, QUICK_TARGET, QUICK_TARGET) for h in pr.comp_holes),
                shape="q:" + (pr.shape or pr.part.id))
        out.append(made[key])
    return out


SHAPE_TOL = 0.005  # mm — 이보다 덜 다르면 같은 모양 (체커 간격 허용오차 0.01mm보다 작게)


def _same_ring(a, b, tol: float = SHAPE_TOL) -> bool:
    """점 수가 같고, 시작점을 돌려 맞추면 모든 점이 tol 안에서 같다."""
    n = len(a)
    if n != len(b):
        return False
    for s in range(n):
        if abs(a[0][0] - b[s][0]) <= tol and abs(a[0][1] - b[s][1]) <= tol and all(
                abs(a[i][0] - b[(i + s) % n][0]) <= tol and abs(a[i][1] - b[(i + s) % n][1]) <= tol
                for i in range(n)):
            return True
    return False


def assign_shape_ids(preps) -> None:
    """같은 모양(계산용 외곽·구멍)의 파트에 같은 shape 값을 준다 — 이름만 다른 복사본이 NFP를 나눠 쓴다.
    DXF에서 같은 글자가 여러 번 들어오면 파트가 따로 생기고 좌표도 0.005mm쯤 달라진다."""
    reps: list = []
    for pr in preps:
        for rep in reps:
            if (_same_ring(pr.comp_outer, rep.comp_outer) and len(pr.comp_holes) == len(rep.comp_holes)
                    and all(_same_ring(h, g) for h, g in zip(pr.comp_holes, rep.comp_holes))):
                pr.shape = rep.shape
                break
        else:
            pr.shape = pr.part.id
            reps.append(pr)


def nest(
    data: dict,
    progress_cb: Callable[[dict], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    stage_cb: Callable[[dict], None] | None = None,
) -> dict:
    """stage_cb: 계산 단계 알림 {"stage": "prepare"|"place"|"optimize", "done", "total"} (진행 막대용)."""
    parts, sheets, config = parse_input(data)
    half = config.effective_gap / 2.0

    def stage(name: str, done: int, total: int) -> None:
        if stage_cb:
            stage_cb({"stage": name, "done": done, "total": total})

    prep_by_id = {}
    for i, p in enumerate(parts, 1):
        prep_by_id[p.id] = prepare_part(p, half)
        stage("prepare", i, len(parts))
    assign_shape_ids(list(prep_by_id.values()))

    # 실행 전 검증: 어떤 시트/회전에도 들어가지 않는 파트
    too_big = [
        f"too_big:{p.id}"
        for p in parts
        if not any(
            ifp_rect(s.width, s.height, s.margin, rotate_deg(prep_by_id[p.id].comp_outer, r))
            is not None
            for s in sheets
            if s.group == p.group
            for r in p.rotations
        )
    ]
    if too_big:
        raise NestInputError(too_big)

    # quantity 전개, 우선순위(높음 먼저) → 면적 내림차순 (GA 항등 순열 = 탐욕 배치 순서)
    instances = [prep_by_id[p.id] for p in parts for _ in range(p.quantity)]
    instances.sort(key=lambda pr: (pr.part.priority, -pr.area))
    # 회전 유전자 선택지: 허용 회전 + '자동'(None = 놓을 때 허용 회전을 모두 겨룸)
    # 자유 회전 파트도 후보는 세운 방향 4개 — 다른 파트와 같이 '자동'(None)을 하나 더 둔다
    allowed = [tuple(pr.part.rotations) + ((None,)
                                           if len(pr.part.rotations) > 1 else ())
               for pr in instances]
    priority_of = [pr.part.priority for pr in instances]
    has_priority = len(set(priority_of)) > 1

    cache = NfpCache()
    widest_sheet = max(s.width for s in sheets)
    deadline = time.monotonic() + config.time_limit_s
    n_workers = worker_count(len(instances), max(4, config.population))
    # 풀은 기준선을 계산하는 동안 뜬다
    pool = _LazyPool(n_workers, instances, sheets, config, priority_of, deadline) if n_workers else None
    user_stop = should_stop or (lambda: False)
    cache_path = None  # GA 동시 평가 프로세스가 불러올 NFP 파일

    def hard_stop() -> bool:
        return user_stop() or time.monotonic() >= deadline

    best: dict = {}

    def evaluate(order: list[int], rotations: list[float]) -> PlacementOutcome:
        if hard_stop() and best:
            raise _StopNesting()
        if has_priority:
            # 우선순위가 높은 파트를 항상 먼저 놓는다 — 같은 우선순위 안에서만 GA 순서를 따른다
            order = sorted(order, key=lambda i: priority_of[i])
        return place_all(instances, order, rotations, sheets, config, cache, should_stop=hard_stop)

    def evaluate_batch(items):
        out = []
        while items and pool.ready() is None:  # 풀이 아직 안 떴으면 이 프로세스에서 하나씩
            out.append(evaluate(*items[0]))
            items = items[1:]
        if not items:
            return out
        if hard_stop() and best:
            raise _StopNesting()
        res = pool.ready().map_async(_pool_eval, [(o, r, cache_path) for o, r in items], chunksize=1)
        while not res.ready():
            res.wait(0.05)
            if user_stop():  # 기한은 각 프로세스가 스스로 지킨다 (남은 파트를 미배치로 끝냄)
                raise _StopNesting()
            if time.monotonic() > deadline + POOL_GRACE_S:  # 작업 프로세스가 뜨지 못하는 등 응답이 없으면
                raise _StopNesting()
        return out + res.get()

    floor: dict = {}   # 기준선·열 무늬 중 고른 것 — GA가 이보다 나을 때만 바꾼다

    def pick(outcome: PlacementOutcome) -> PlacementOutcome:
        f = floor.get("outcome")
        if f is None:
            return outcome
        if floor.get("pattern") and _prefer_pattern(f, outcome, widest_sheet):
            return f
        return outcome if outcome.fitness < f.fitness else f

    def on_gen(gen: int, outcome: PlacementOutcome) -> None:
        chosen = pick(outcome)
        best["gen"], best["outcome"] = gen, chosen
        stage("optimize", gen, 0)
        if progress_cb:
            progress_cb(_to_dict(gen, chosen))

    # 세대 0: 탐욕(항등 순열) 기준선 — 중지 시에도 항상 결과가 있도록 먼저 계산
    # (중지 요청은 기준선 계산 중에도 인스턴스 단위로 반영된다: FR-3.6)
    # 배열 시간은 보지 않는다 — 시간이 모자라 파트가 미배치로 남지 않게 첫 배치는 끝까지 마친다.
    try:
        # 빠른 첫 결과: 거친 모양으로 1~2초 안에 배치해 먼저 보여 준다 (정밀 배치는 그 뒤에 다듬음)
        # 파트마다 한 방향만 먼저 시험 (안 들어갈 때만 나머지 방향) — 네 방향을 모두 겨루면 4배 느리다
        quick = place_all(_quick_preps(instances), list(range(len(instances))),
                          [auto_rotations_of(pr.part)[0] for pr in instances], sheets, config, NfpCache(),
                          should_stop=user_stop)
        best["gen"], best["outcome"] = 0, quick
        if progress_cb:
            progress_cb(_to_dict(0, quick))
        if pool is not None:
            _precompute_nfps(list(prep_by_id.values()), cache, pool, user_stop,
                             lambda d, t: stage("precompute", d, t))
        baseline = place_all(
            instances, list(range(len(instances))), [None if None in a else a[0] for a in allowed], sheets, config, cache,
            should_stop=user_stop, on_placed=lambda d, t: stage("place", d, t),
        )
        stage("place", len(instances), len(instances))
        floor["outcome"] = baseline if baseline.fitness <= quick.fitness else quick  # 중지로 정밀 배치가 덜 끝났으면 빠른 결과
        # 같은 파트만 있으면 열 무늬 배치(한 열을 ㄱ·ㄴ으로 쌓고 반복)도 만들어 비교
        try:
            pattern = None if hard_stop() else pattern_layout(instances, sheets, config, cache)
        except Exception:  # noqa: BLE001 — 무늬 배치 실패는 기준선으로
            pattern = None
        if _prefer_pattern(pattern, baseline, widest_sheet):
            floor.update(outcome=pattern, pattern=True)
        best["gen"], best["outcome"] = 0, floor["outcome"]
        stage("optimize", 0, 0)
        if progress_cb:
            progress_cb(_to_dict(0, floor["outcome"]))
        if hard_stop():
            return _to_dict(0, floor["outcome"])

        if pool is not None:
            try:
                fd, cache_path = tempfile.mkstemp(prefix="nestkit_nfp_", suffix=".pkl")
                with os.fdopen(fd, "wb") as f:
                    pickle.dump(cache._store, f, protocol=pickle.HIGHEST_PROTOCOL)
            except OSError:
                cache_path = None
        try:
            gens, ga_best = run_ga(
                len(instances), allowed, evaluate, config,
                on_generation=on_gen, should_stop=hard_stop, deadline=deadline,
                evaluate_batch=evaluate_batch if pool is not None else None,
            )
            final_gen, final_outcome = gens, pick(ga_best)
        except _StopNesting:
            final_gen, final_outcome = best["gen"], best["outcome"]

        return _to_dict(final_gen, final_outcome)
    finally:
        if pool is not None:
            pool.close()
        if cache_path:
            try:
                os.remove(cache_path)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# 프로세스 분리 래퍼 (Windows spawn 호환: 워커는 모듈 최상위 함수)
# ---------------------------------------------------------------------------


def _worker(input_json: str, conn) -> None:
    data = json.loads(input_json)
    stop_flag = {"v": False}

    def should_stop() -> bool:
        while conn.poll():
            msg = conn.recv()
            if msg == "stop":
                stop_flag["v"] = True
        return stop_flag["v"]

    def progress(d: dict) -> None:
        conn.send({"type": "progress", "result": d})

    try:
        result = nest(data, progress_cb=progress, should_stop=should_stop)
        conn.send({"type": "final", "result": result})
    except NestInputError as e:
        conn.send({"type": "error", "errors": e.errors})
    except Exception as e:  # noqa: BLE001 — 프로세스 경계: 원문 전달
        conn.send({"type": "error", "errors": [f"internal:{e!r}"]})
    finally:
        conn.close()


class EngineProcess:
    """애드인(M2)이 사용할 별도 프로세스 실행기."""

    def __init__(self) -> None:
        self._proc: mp.Process | None = None
        self._conn = None
        self._final: dict | None = None
        self._last_progress: dict | None = None

    def start(self, data: dict) -> None:
        ctx = mp.get_context("spawn")
        self._conn, child = ctx.Pipe(duplex=True)
        self._proc = ctx.Process(target=_worker, args=(json.dumps(data), child), daemon=True)
        self._proc.start()
        child.close()

    def _drain(self, timeout: float = 0.0) -> None:
        if self._conn is None:
            return
        try:
            while self._conn.poll(timeout):
                msg = self._conn.recv()
                timeout = 0.0
                if msg["type"] == "progress":
                    self._last_progress = msg["result"]
                elif msg["type"] == "final":
                    self._final = msg["result"]
                elif msg["type"] == "error":
                    raise NestInputError(msg["errors"])
        except (EOFError, BrokenPipeError, OSError):
            pass

    def poll(self) -> dict | None:
        """새 진행/최종 결과 dict 또는 None."""
        before = (self._last_progress, self._final)
        self._drain()
        if self._final is not None and self._final is not before[1]:
            return self._final
        if self._last_progress is not None and self._last_progress is not before[0]:
            return self._last_progress
        return None

    def stop(self) -> dict:
        """중지 요청 후 최종(최량) 결과 반환 (≤2초 목표)."""
        if self._conn is not None and self._final is None:
            try:
                self._conn.send("stop")
            except (BrokenPipeError, OSError):
                pass
            deadline = time.monotonic() + 2.0
            while self._final is None and time.monotonic() < deadline:
                self._drain(timeout=0.1)
        if self._proc is not None:
            self._proc.join(timeout=1.0)
            if self._proc.is_alive():
                self._proc.terminate()
                self._proc.join(timeout=1.0)
        if self._final is not None:
            return self._final
        if self._last_progress is not None:
            return self._last_progress
        raise RuntimeError("엔진이 결과를 반환하지 못했습니다")

    @property
    def final_result(self) -> dict | None:
        """프로세스가 보낸 최종 결과 (아직 없으면 None)."""
        return self._final

    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.is_alive()
