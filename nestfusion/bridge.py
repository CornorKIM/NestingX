"""Fusion 브리지 — 로컬 서버 스레드의 요청을 Fusion 메인 스레드에서 실행한다.

Fusion API는 메인 스레드에서만 안전하다. 서버 스레드는 사용자 이벤트(custom event)를
발생시키고 결과를 기다린다. 이 모듈은 Fusion 안에서만 import된다.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid

import adsk.cam
import adsk.core
import adsk.fusion

from nestengine.io_json import validate_input

from .camsetup import (
    choice_candidates,
    find_product,
    first_accepted,
    order_box_point_candidates,
    sheet_origin_cm,
    set_choice,
    stock_point_candidates,
    wcs_matches,
)
from .results import (
    ATTR_APPLY,
    ATTR_GROUP,
    SETUPS_PREFIX,
    delete_rank,
    is_single_component_error,
    latest_group,
    new_apply_id,
)
from .assembly import occurrence_bodies, part_name
from .geom import Frame, chain_segments, drop_filled_holes, face_frame, placement_matrix, project_loop

log = logging.getLogger("nestkit")

TOLERANCE_CM = 0.01          # 곡선 모서리 분할 허용오차 0.1mm
SHEET_GAP_MM = 50.0          # 결과 원판 사이 간격
SHEET_OPACITY = 0.1          # 결과 원판 불투명도 (1.0 = 불투명, 0.0 = 투명)
DEFAULT_ROTATIONS = [0, 90, 180, 270]


# ---------------------------------------------------------------- 메인 스레드 실행기


class MainThreadRunner:
    EVENT_ID = "NestKit_MainThreadCall"

    def __init__(self, app: adsk.core.Application) -> None:
        self.app = app
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()
        try:
            app.unregisterCustomEvent(self.EVENT_ID)
        except Exception:  # noqa: BLE001 — 이전 실행의 잔여 등록 없음
            pass
        self.event = app.registerCustomEvent(self.EVENT_ID)
        self.handler = _CallHandler(self)
        self.event.add(self.handler)

    def call(self, fn, *args, timeout: float = 180.0):
        job_id = uuid.uuid4().hex
        job = {"fn": fn, "args": args, "done": threading.Event(), "result": None, "error": None}
        with self.lock:
            self.jobs[job_id] = job
        self.app.fireCustomEvent(self.EVENT_ID, job_id)
        if not job["done"].wait(timeout):
            with self.lock:
                self.jobs.pop(job_id, None)
            raise TimeoutError("Fusion이 응답하지 않습니다. 실행 중인 명령을 끝낸 뒤 다시 시도하세요.")
        if job["error"] is not None:
            raise job["error"]
        return job["result"]

    def run_job(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.pop(job_id, None)
        if job is None:
            return
        try:
            job["result"] = job["fn"](*job["args"])
        except Exception as e:  # noqa: BLE001 — 호출한 스레드로 전달
            log.exception("메인 스레드 작업 실패")
            job["error"] = e
        finally:
            job["done"].set()

    def close(self) -> None:
        try:
            self.event.remove(self.handler)
            self.app.unregisterCustomEvent(self.EVENT_ID)
        except Exception:  # noqa: BLE001
            pass


class _CallHandler(adsk.core.CustomEventHandler):
    def __init__(self, runner: MainThreadRunner) -> None:
        super().__init__()
        self.runner = runner

    def notify(self, args):
        self.runner.run_job(args.additionalInfo)


# ---------------------------------------------------------------- 브리지


class FusionBridge:
    """demo.server가 호출하는 인터페이스: info / selection_parts / apply (모두 스레드 안전)."""

    def __init__(self, app: adsk.core.Application, runner: MainThreadRunner) -> None:
        self.app = app
        self.runner = runner
        self.sources: dict[str, adsk.fusion.BRepBody] = {}
        self.counter = 0
        self.session = uuid.uuid4().hex[:6]  # 키가 Fusion을 다시 켠 뒤의 예전 작업 파일과 겹치지 않게

    def info(self) -> dict:
        return self.runner.call(self._info)

    def selection_parts(self) -> dict:
        return self.runner.call(self._selection_parts)

    def apply(self, data: dict, result: dict, thickness_mm: float, options: dict | None = None) -> dict:
        return self.runner.call(self._apply, data, result, thickness_mm, options or {})

    def select(self, source: dict | None) -> dict:
        """파트의 원본(바디·스케치)을 Fusion 화면에서 선택한다. None이면 선택만 비운다."""
        return self.runner.call(self._select, source)

    def _new_key(self) -> str:
        self.counter += 1
        return f"b{self.session}-{self.counter}"

    def _select(self, source: dict | None) -> dict:
        sel = self.app.userInterface.activeSelections
        sel.clear()
        if not source:
            return {"selected": 0}
        ent = None
        if source.get("kind") == "fusion":
            # 컴포넌트 안 바디는 원본(native)을 선택할 수 없어 어셈블리 문맥 토큰을 먼저 쓴다
            ent = next((b for b in (adsk.fusion.BRepBody.cast(e) for e in
                                    self._design().findEntityByToken(source["select_token"])) if b),
                       None) if source.get("select_token") else None
            ent = ent or self._resolve(source)
        elif source.get("kind") == "sketch":
            ent = self._resolve_sketch(source)
        if not ent:
            return {"selected": 0}
        sel.add(ent)
        return {"selected": 1}

    def _resolve_sketch(self, source: dict):
        """토큰으로 찾고, 없으면 이름이 하나뿐일 때만 (이름이 같은 스케치가 여럿이면 틀리게 고르지 않음)."""
        design = self._design()
        token = source.get("token")
        if token:
            for e in design.findEntityByToken(token):
                sk = adsk.fusion.Sketch.cast(e)
                if sk:
                    return sk
        name = source.get("sketch")
        if not name:
            return None
        found = [sk for sk in (c.sketches.itemByName(name) for c in design.allComponents) if sk]
        return found[0] if len(found) == 1 else None

    # -- 메인 스레드 -----------------------------------------------------
    def _design(self) -> adsk.fusion.Design:
        doc = self.app.activeDocument
        if doc is None:
            raise ValueError("열린 Fusion 문서가 없습니다")
        design = adsk.fusion.Design.cast(find_product(doc.products, "DesignProductType"))
        if design is None:
            raise ValueError("이 문서에는 디자인이 없습니다")
        return design

    def _info(self) -> dict:
        doc = self.app.activeDocument
        return {"document": doc.name if doc else ""}

    def _selection_parts(self) -> dict:
        sels = self.app.userInterface.activeSelections
        items: list[tuple[adsk.fusion.BRepBody, adsk.fusion.BRepFace | None]] = []
        profiles: list = []   # 스케치 프로파일 (닫힌 영역)
        sketches: list = []   # 스케치 전체
        for i in range(sels.count):
            ent = sels.item(i).entity
            body = adsk.fusion.BRepBody.cast(ent)
            face = adsk.fusion.BRepFace.cast(ent)
            occ = adsk.fusion.Occurrence.cast(ent)
            comp = adsk.fusion.Component.cast(ent)
            prof = adsk.fusion.Profile.cast(ent)
            sk = adsk.fusion.Sketch.cast(ent)
            if body:
                items.append((body, None))
            elif face:
                items.append((face.body, face))
            elif occ:  # 묶음 컴포넌트면 하위 구성요소의 바디까지
                items.extend((b, None) for b in occurrence_bodies(occ))
            elif comp:
                items.extend((b, None) for b in comp.bRepBodies if b.isVisible)
                for child in comp.occurrences:
                    items.extend((b, None) for b in occurrence_bodies(child))
            elif prof:
                profiles.append(prof)
            elif sk:
                sketches.append(sk)
        if not items and not profiles and not sketches:
            raise ValueError("Fusion 화면에서 파트로 쓸 바디(또는 컴포넌트·면·스케치 영역·스케치)를 먼저 선택하세요")
        # 묶음과 그 안의 구성요소를 함께 고르면 같은 바디가 두 번 들어온다 — 한 번만
        seen, unique = set(), []
        for body, face in items:
            key = (body.entityToken, face.entityToken if face else "")
            if key not in seen:
                seen.add(key)
                unique.append((body, face))
        items = unique

        parts, warnings = [], []
        for body, face in items:
            try:
                parts.append(self._body_to_part(body, face))
            except ValueError as e:
                warnings.append(f"{body.name}: {e}")
        sketch_parts, sketch_warnings = self._sketch_parts(profiles, sketches)
        parts.extend(sketch_parts)
        warnings.extend(sketch_warnings)
        return {"parts": parts, "warnings": warnings}

    # -- 스케치 프로파일 (D3) ----------------------------------------------
    def _sketch_parts(self, profiles: list, sketches: list) -> tuple[list[dict], list[str]]:
        """골라 둔 스케치 영역 + 스케치 전체 → 파트. 두께가 없어 Fusion 적용 때 원판 두께만큼 돌출된다."""
        found: list[dict] = []
        warnings: list[str] = []
        for prof in profiles:
            sk = prof.parentSketch
            try:
                outer, holes = self._profile_rings(prof)
                found.append({"sketch": sk.name, "token": getattr(sk, "entityToken", ""), "outer": outer, "holes": holes})
            except ValueError as e:
                warnings.append(f"{sk.name}: {e}")
        for sk in sketches:
            items = []
            for prof in sk.profiles:
                try:
                    outer, holes = self._profile_rings(prof)
                    items.append({"sketch": sk.name, "token": getattr(sk, "entityToken", ""),
                                  "outer": outer, "holes": holes})
                except ValueError as e:
                    warnings.append(f"{sk.name}: {e}")
            if not items:
                warnings.append(f"{sk.name}: 닫힌 영역(프로파일)이 없습니다")
            found.extend(drop_filled_holes(items))  # 구멍을 채우는 영역은 파트가 아니라 구멍

        parts = []
        count: dict[str, int] = {}
        for it in found:
            count[it["sketch"]] = count.get(it["sketch"], 0) + 1
            name = f"{it['sketch']}-{count[it['sketch']]}"
            minx = min(x for x, _ in it["outer"])
            miny = min(y for _, y in it["outer"])

            def norm(ring, mx=minx, my=miny):
                return [[round(x - mx, 4), round(y - my, 4)] for x, y in ring]

            part = {"id": name, "outer": norm(it["outer"]), "holes": [norm(h) for h in it["holes"]],
                    "quantity": 1, "rotations": list(DEFAULT_ROTATIONS),
                    "source": {"kind": "sketch", "sketch": it["sketch"],
                               **({"token": it["token"]} if it.get("token") else {})}}
            errors = validate_input({"parts": [part], "sheets": [{"id": "s", "width": 1e9, "height": 1e9}],
                                     "config": {"tool_diameter": 0}})
            if errors:
                warnings.append(f"{name}: 형상이 올바르지 않습니다 — " + "; ".join(errors))
                continue
            parts.append(part)
        return parts, warnings

    @staticmethod
    def _profile_rings(prof) -> tuple[list, list]:
        """프로파일 → (외곽, [구멍]) 스케치 평면 2D(mm). 곡선 좌표가 모델 공간으로 오면 스케치 공간으로 바꾼다."""
        sk = prof.parentSketch
        outer, holes = None, []
        for loop in prof.profileLoops:
            segs = []
            for pc in loop.profileCurves:
                ev = pc.geometry.evaluator
                ok, p0, p1 = ev.getParameterExtents()
                ok2, stroke = ev.getStrokes(p0, p1, TOLERANCE_CM)
                if not (ok and ok2):
                    raise ValueError("스케치 곡선을 분할하지 못했습니다")
                segs.append([(q.x, q.y, q.z) for q in stroke])
            if any(abs(z) > 1e-6 for seg in segs for _, _, z in seg):
                segs = [[FusionBridge._to_sketch(sk, p) for p in seg] for seg in segs]
            ring = chain_segments([[(x * 10.0, y * 10.0) for x, y, _ in seg] for seg in segs])
            if loop.isOuter:
                outer = ring
            else:
                holes.append(ring)
        if outer is None:
            raise ValueError("외곽 윤곽을 찾지 못했습니다")
        return outer, holes

    @staticmethod
    def _to_sketch(sk, p):
        q = sk.modelToSketchSpace(adsk.core.Point3D.create(*p))
        return (q.x, q.y, q.z)

    def _body_to_part(self, body: adsk.fusion.BRepBody, face: adsk.fusion.BRepFace | None) -> dict:
        # Fusion 화면 선택은 어셈블리 문맥(프록시)으로만 된다 — 원본으로 바꾸기 전에 토큰을 남겨 둔다.
        select_token = body.entityToken if body.assemblyContext else ""
        comp = body.parentComponent
        name = part_name(body.name, None if comp == self._design().rootComponent else comp)
        # 어셈블리 문맥(프록시)은 컴포넌트 고유 좌표로 통일 — 투영과 복사가 같은 좌표계를 쓰게 한다.
        if body.assemblyContext:
            body = body.nativeObject
            face = face.nativeObject if face else None
        if not body.isSolid:
            raise ValueError("솔리드 바디가 아닙니다")
        if face is None:
            planes = [f for f in body.faces
                      if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType]
            if not planes:
                raise ValueError("평면이 없어 기준면을 정할 수 없습니다")
            face = max(planes, key=lambda f: f.area)
        elif face.geometry.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
            raise ValueError("선택한 면이 평면이 아닙니다")

        plane = adsk.core.Plane.cast(face.geometry)
        p = face.pointOnFace
        ok, normal = face.evaluator.getNormalAtPoint(p)  # 바디 바깥쪽 법선
        if not ok:
            raise ValueError("면의 법선을 구하지 못했습니다")
        u = plane.uDirection
        frame = face_frame((p.x, p.y, p.z), (normal.x, normal.y, normal.z), (u.x, u.y, u.z))

        outer, holes = None, []
        for loop in face.loops:
            pts = project_loop(frame, self._loop_points(loop))
            if loop.isOuter:
                outer = pts
            else:
                holes.append(pts)
        if not outer or len(outer) < 3:
            raise ValueError("외곽 윤곽을 읽지 못했습니다")
        minx = min(x for x, _ in outer)
        miny = min(y for _, y in outer)

        obb = self.app.measureManager.getOrientedBoundingBox(
            body, adsk.core.Vector3D.create(*frame.u), adsk.core.Vector3D.create(*frame.v))
        thickness_mm = round(obb.height * 10.0, 3)

        key = self._new_key()
        self.sources[key] = body

        def norm(ring):
            return [[round(x - minx, 4), round(y - miny, 4)] for x, y in ring]

        part = {
            "id": name,
            "outer": norm(outer),
            "holes": [norm(h) for h in holes],
            "quantity": 1,
            "rotations": list(DEFAULT_ROTATIONS),
            "source": {
                "kind": "fusion", "key": key, "token": body.entityToken,
                "frame": frame.to_dict(), "minx": minx, "miny": miny, "thickness_mm": thickness_mm,
                "material": body.material.name if body.material else "",
                **({"select_token": select_token} if select_token else {}),
            },
        }
        errors = validate_input({"parts": [part], "sheets": [{"id": "s", "width": 1e9, "height": 1e9}],
                                 "config": {"tool_diameter": 0}})
        if errors:
            raise ValueError("형상이 올바르지 않습니다 — " + "; ".join(errors))
        return part

    @staticmethod
    def _loop_points(loop: adsk.fusion.BRepLoop) -> list[tuple[float, float, float]]:
        pts: list[tuple[float, float, float]] = []
        for co in loop.coEdges:
            ev = co.edge.evaluator
            ok, p0, p1 = ev.getParameterExtents()
            ok2, stroke = ev.getStrokes(p0, p1, TOLERANCE_CM)
            if not (ok and ok2):
                raise ValueError("모서리를 분할하지 못했습니다")
            seg = [(q.x, q.y, q.z) for q in stroke]
            if co.isOpposedToEdge:
                seg.reverse()
            if pts and seg:
                seg = seg[1:]
            pts.extend(seg)
        if len(pts) > 1 and all(abs(a - b) < 1e-9 for a, b in zip(pts[0], pts[-1])):
            pts.pop()
        return pts

    def _resolve(self, src: dict) -> adsk.fusion.BRepBody | None:
        body = self.sources.get(src.get("key", ""))
        if body is not None and body.isValid:
            return body
        token = src.get("token")
        if token:
            for ent in self._design().findEntityByToken(token):
                b = adsk.fusion.BRepBody.cast(ent)
                if b:
                    return b
        return None

    def _is_part_design(self, design) -> bool:
        """부품 디자인 문서(컴포넌트 하나만 허용)인지. 이 속성이 없는 Fusion 버전이면 False (추가 시 오류로 판단)."""
        try:
            intent = design.designIntent
            part = adsk.fusion.DesignIntentTypes.PartDesignIntentType
        except Exception:  # noqa: BLE001
            return False
        return intent == part

    def _apply(self, data: dict, result: dict, thickness_mm: float, options: dict | None = None) -> dict:
        options = options or {}
        design = self._design()
        root = design.rootComponent
        parts = {p["id"]: p for p in data["parts"]}
        sheets = {s["id"]: s for s in data["sheets"]}
        placements = result.get("placements", [])
        if not placements:
            raise ValueError("배치된 파트가 없습니다")

        used: list[tuple[str, int]] = []
        for pl in placements:
            key = (pl["sheet_id"], pl["sheet_index"])
            if key not in used:
                used.append(key)
        offsets: dict[tuple[str, int], float] = {}
        x = 0.0
        for key in used:
            offsets[key] = x
            x += sheets[key[0]]["width"] + SHEET_GAP_MM
        def sheet_t_cm(sheet_id: str) -> float:
            """원판에 두께가 지정돼 있으면(두께별 그룹) 그 값, 아니면 화면의 원판 두께."""
            t = sheets[sheet_id].get("thickness") or thickness_mm
            return float(t) / 10.0

        # 결과는 'Nest Result' 컴포넌트에. 부품 디자인 문서는 컴포넌트를 더 만들 수 없으므로 루트에 바로 만든다.
        self.counter += 1
        apply_id = new_apply_id(self.counter)
        occ = None
        if not self._is_part_design(design):
            try:
                occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            except RuntimeError as e:
                if not is_single_component_error(e):
                    raise
                log.info("부품 디자인 문서 — 결과를 루트에 만듭니다 (%s)", e)
        in_root = occ is None
        comp = root if in_root else occ.component
        tagged: list = []

        def tag(ent) -> None:
            """되돌리기용 표시. 실패해도 적용은 계속한다."""
            if ent is None:
                return
            try:
                ent.attributes.add(ATTR_GROUP, ATTR_APPLY, apply_id)
            except Exception:  # noqa: BLE001
                log.warning("적용 표시를 붙이지 못함: %s", getattr(ent, "name", ent))
            tagged.append(ent)

        if in_root:
            log.info("적용 %s: 루트 컴포넌트에 만듦", apply_id)
        else:
            comp.name = "Nest Result"
            tag(occ)
        missing: list[str] = []
        warnings_early: list[str] = []   # 형상을 만드는 동안 생긴 경고 (포켓 실패 등)
        base = None
        bodies_by_name: dict[str, object] = {}
        try:
            tbm = adsk.fusion.TemporaryBRepManager.get()
            if design.designType == adsk.fusion.DesignTypes.ParametricDesignType:
                base = comp.features.baseFeatures.add()
                base.startEdit()
                if in_root:
                    tag(base)

            def add_body(tmp, name):
                b = comp.bRepBodies.add(tmp, base) if base else comp.bRepBodies.add(tmp)
                b.name = name
                if not base:
                    bodies_by_name[name] = b
                    if in_root:
                        tag(b)

            sheet_names: list[str] = []
            sheet_name_of: dict[tuple[str, int], str] = {}
            part_names_of: dict[tuple[str, int], list[str]] = {key: [] for key in used}

            for key in used:
                s = sheets[key[0]]
                ox = offsets[key]
                t_cm = sheet_t_cm(key[0])
                center = adsk.core.Point3D.create((ox + s["width"] / 2) / 10.0, s["height"] / 20.0, -t_cm / 2)
                obb = adsk.core.OrientedBoundingBox3D.create(
                    center, adsk.core.Vector3D.create(1, 0, 0), adsk.core.Vector3D.create(0, 1, 0),
                    s["width"] / 10.0, s["height"] / 10.0, t_cm)
                sheet_name = f"원판 {key[0]}-{key[1] + 1}"
                add_body(tbm.createBox(obb), sheet_name)
                sheet_names.append(sheet_name)
                sheet_name_of[key] = sheet_name

            file_parts = []
            for pl in placements:
                part = parts[pl["part_id"]]
                src = part.get("source") or {}
                name = f"{pl['part_id']}#{pl['instance']}"
                ox = offsets[(pl["sheet_id"], pl["sheet_index"])]
                if src.get("kind") != "fusion":
                    file_parts.append((pl, part, name, ox))
                    continue
                body = self._resolve(src)
                if body is None:
                    missing.append(name)
                    continue
                m = placement_matrix(Frame.from_dict(src["frame"]), src["minx"], src["miny"],
                                     pl["rotation"], pl["x"], pl["y"], ox)
                mat = adsk.core.Matrix3D.create()
                for r in range(4):
                    for c in range(4):
                        mat.setCell(r, c, m[r * 4 + c])
                tmp = tbm.copy(body)
                tbm.transform(tmp, mat)
                add_body(tmp, name)
                part_names_of[(pl["sheet_id"], pl["sheet_index"])].append(name)
            if base:
                base.finishEdit()
                # 기본 피처 편집이 끝난 뒤 다시 찾아야 유효한 바디 객체를 얻는다 (이 피처의 바디만 — 이름이 겹쳐도 안전)
                for i in range(base.bodies.count):
                    b = base.bodies.item(i)
                    bodies_by_name.setdefault(b.name, b)

            # 원판은 모델로 남기되 화면에서 선택되지 않게, 불투명도 10%로 비쳐 보이게 (파트가 잘 보이도록).
            for sheet_name in sheet_names:
                b = bodies_by_name.get(sheet_name)
                if b:
                    b.isSelectable = False
                    b.opacity = SHEET_OPACITY

            for pl, part, name, ox in file_parts:
                sk, feat = self._extrude_part(comp, part, pl, ox, sheet_t_cm(pl["sheet_id"]), name)
                if in_root:
                    tag(feat)
                    tag(sk)
                if feat.bodies.count:
                    bodies_by_name[name] = feat.bodies.item(0)
                    for pk_ent in self._cut_pockets(comp, part, pl, ox, feat.bodies.item(0), name,
                                                    warnings_early):
                        if in_root:
                            tag(pk_ent)
                part_names_of[(pl["sheet_id"], pl["sheet_index"])].append(name)
        except Exception:
            try:  # 롤백: 편집 중인 기본 피처를 닫고 만들던 결과 제거
                if base is not None and base.isValid:
                    base.finishEdit()
            except Exception:  # noqa: BLE001
                pass
            if occ is not None:
                occ.deleteMe()
            else:
                self._delete_entities(tagged)
            raise

        made = len(placements) - len(missing)
        warnings = list(warnings_early)
        n_cuts = 0
        for cut in options.get("remnant_cuts") or []:  # 잔재 절단선 — 실패해도 형상은 유지
            key = (cut["sheet_id"], cut["sheet_index"])
            if key not in offsets:
                continue
            try:
                sk = self._remnant_cut_sketch(comp, cut, sheets[key[0]], offsets[key], sheet_name_of[key])
                if in_root:
                    tag(sk)
                n_cuts += 1
            except Exception as e:  # noqa: BLE001
                log.exception("잔재 절단선 실패")
                warnings.append(f"{sheet_name_of[key]}: 잔재 절단선을 만들지 못했습니다 ({e})")
        n_common = 0
        if (data.get("config") or {}).get("common_line"):  # 공통선 절단 경로 — 실패해도 형상은 유지
            try:
                from nestengine.cutpath import common_line_paths

                for path in common_line_paths(data, result):
                    key = (path["sheet_id"], path["sheet_index"])
                    if key not in offsets:
                        continue
                    sk = self._common_cut_sketch(comp, path, offsets[key], sheet_name_of[key])
                    if in_root:
                        tag(sk)
                    n_common += 1
            except Exception as e:  # noqa: BLE001
                log.exception("공통선 절단 경로 실패")
                warnings.append(f"공통선 절단 경로를 만들지 못했습니다: {e}")
        if missing:
            warnings.append("원본 바디를 찾지 못해 건너뜀: " + ", ".join(missing))
        if result.get("unplaced"):
            warnings.append(f"미배치 파트 {len(result['unplaced'])}개는 만들지 않았습니다")
        where = "루트 컴포넌트(부품 디자인 문서)" if in_root else "'Nest Result' 컴포넌트"
        message = f"{where}에 원판 {len(used)}장, 파트 {made}개를 만들었습니다"
        if n_cuts:
            message += f" · 잔재 절단선 {n_cuts}개"
        if n_common:
            message += f" · 공통선 절단 경로 스케치 {n_common}개"
        engrave = options.get("engrave") or {}
        if engrave.get("enabled"):  # 파트 번호 각인 — 실패해도 형상은 유지
            try:
                n_text, n_skip = self._engrave_sketches(comp, data, placements, used, offsets, sheet_name_of,
                                                        float(engrave.get("height_mm", 10.0)),
                                                        on_sketch=tag if in_root else None)
                message += f" · 파트 번호 {n_text}개"
                if n_skip:
                    warnings.append(f"너무 작아 번호를 넣지 못한 파트 {n_skip}개")
            except Exception as e:  # noqa: BLE001
                log.exception("파트 번호 각인 실패")
                warnings.append(f"파트 번호를 만들지 못했습니다: {e}")

        # CAM 셋업은 형상을 다 만든 뒤 덧붙이는 작업 — 실패해도 형상은 그대로 두고 경고만 한다.
        if options.get("cam_setup"):
            try:
                n_setups, cam_warnings, setup_names = self._create_cam_setups(
                    occ, bodies_by_name, used, sheet_name_of, part_names_of, offsets,
                    lambda sid: sheet_t_cm(sid) * 10.0, options.get("z_origin", "top"),
                    options.get("cam_type", "milling"))
                warnings.extend(cam_warnings)
                if setup_names:
                    try:  # 되돌리기 때 함께 지울 셋업 이름
                        design.attributes.add(ATTR_GROUP, SETUPS_PREFIX + apply_id, json.dumps(setup_names))
                    except Exception:  # noqa: BLE001
                        log.warning("셋업 이름을 기록하지 못함")
                if n_setups:
                    z_label = "윗면" if options.get("z_origin", "top") == "top" else "아랫면"
                    message += f" · CAM 셋업 {n_setups}개 (스톡 = 원판, 스톡 원점 = 원판 {z_label} 왼쪽 아래 모서리)"
            except Exception as e:  # noqa: BLE001 — 형상은 유지
                log.exception("CAM 셋업 생성 실패")
                warnings.append(f"CAM 셋업을 만들지 못했습니다: {e}")
        return {"message": message, "warnings": warnings}

    # ---------------------------------------------------------------- 되돌리기 (D1)

    def undo_apply(self) -> dict:
        return self.runner.call(self._undo_apply)

    @staticmethod
    def _delete_entities(entities) -> int:
        n = 0
        for ent in sorted(entities, key=lambda e: delete_rank(getattr(e, "objectType", ""))):
            try:
                if getattr(ent, "isValid", True) and ent.deleteMe():
                    n += 1
            except Exception:  # noqa: BLE001 — 이미 함께 지워진 것 등
                log.info("지우지 못함(이미 지워짐?): %s", getattr(ent, "objectType", ent))
        return n

    def _undo_apply(self) -> dict:
        """가장 최근에 적용한 결과(컴포넌트 또는 루트에 만든 것)와 그 CAM 셋업을 지운다."""
        design = self._design()
        pairs = []
        for attr in design.findAttributes(ATTR_GROUP, ATTR_APPLY):
            ent = attr.parent
            if ent is not None:
                pairs.append((attr.value, ent))
        last, ents, remaining = latest_group(pairs)
        if last is None:
            raise ValueError("되돌릴 NestKit 적용 결과가 없습니다")
        n_setups = 0
        rec = design.attributes.itemByName(ATTR_GROUP, SETUPS_PREFIX + last)
        if rec is not None:
            names = set(json.loads(rec.value or "[]"))
            cam = adsk.cam.CAM.cast(find_product(self.app.activeDocument.products, "CAMProductType"))
            if cam is not None:
                doomed = [cam.setups.item(i) for i in range(cam.setups.count) if cam.setups.item(i).name in names]
                for setup in doomed:
                    try:
                        setup.deleteMe()
                        n_setups += 1
                    except Exception:  # noqa: BLE001
                        log.exception("CAM 셋업 삭제 실패: %s", setup.name)
            rec.deleteMe()
        n = self._delete_entities(ents)
        message = f"마지막 적용 결과를 지웠습니다 (항목 {n}개"
        message += f", CAM 셋업 {n_setups}개)" if n_setups else ")"
        return {"message": message, "remaining": remaining}

    # ---------------------------------------------------------------- CAM 셋업

    def _cam(self):
        """문서의 CAM 제품. 아직 없으면 Manufacture 작업공간을 한 번 열어 만든 뒤 원래 작업공간으로 돌아온다."""
        doc = self.app.activeDocument
        cam = adsk.cam.CAM.cast(find_product(doc.products, "CAMProductType"))
        if cam is None:
            ui = self.app.userInterface
            prev = ui.activeWorkspace
            ws = ui.workspaces.itemById("CAMEnvironment")
            if ws is not None:
                ws.activate()
                cam = adsk.cam.CAM.cast(find_product(doc.products, "CAMProductType"))
                if prev is not None and prev.id != ws.id:
                    prev.activate()
        if cam is None:
            raise ValueError("Manufacture(CAM) 작업공간을 열 수 없습니다")
        return cam

    @staticmethod
    def _choice(param, label: str):
        """선택형 CAM 파라미터 → (파라미터, ChoiceParameterValue, 후보 목록). 아니면 (None, None, []).

        getChoices()의 두 목록(이름·값) 중 어느 쪽이 내부 값인지 가정하지 않고 둘 다 후보로 쓴다.
        """
        if param is None:
            return None, None, []
        cv = adsk.cam.ChoiceParameterValue.cast(param.value)
        if cv is None:
            return param, None, []
        res = cv.getChoices()
        if not res or not res[0]:
            return param, cv, []
        first, second = list(res[1]), list(res[2])
        log.info("CAM 선택지 %s: 현재=%r 목록1=%s 목록2=%s", label, cv.value, first, second)
        return param, cv, choice_candidates(first, second)

    @staticmethod
    def _set_choice(param, cv, candidates: list[str]) -> str | None:
        """후보를 차례로 넣어 Fusion이 받아들인 값 (거부되면 다음 후보)."""
        if cv is None:
            return None
        return first_accepted(candidates, lambda v: set_choice(param, cv, v))

    @staticmethod
    def _wcs(setup):
        origin, x_axis, y_axis, _z = setup.workCoordinateSystem.getAsCoordinateSystem()
        return ((origin.x, origin.y, origin.z), (x_axis.x, x_axis.y, x_axis.z), (y_axis.x, y_axis.y, y_axis.z))

    def _try_box_points(self, setup, target, z_origin: str, preferred: str | None) -> str | None:
        param, cv, values = self._choice(setup.parameters.itemByName("wcs_origin_boxPoint"), "wcs_origin_boxPoint")
        if cv is None:
            return None
        for v in order_box_point_candidates(values, z_origin, preferred):
            try:
                set_choice(param, cv, v)
            except Exception:  # noqa: BLE001 — 이 버전에서 허용되지 않는 값
                log.info("박스 점 %r 거부", v)
                continue
            wcs = self._wcs(setup)
            log.info("박스 점 %r → WCS %s", v, wcs)
            if wcs_matches(*wcs, target):
                return v
        return None

    def _guess_box_point(self, setup, z_origin: str) -> str | None:
        """확인이 안 될 때 최소한 Z0 면은 맞도록, 원하는 면의 모서리 점을 넣어 둔다."""
        param, cv, values = self._choice(setup.parameters.itemByName("wcs_origin_boxPoint"), "wcs_origin_boxPoint")
        if cv is None:
            return None
        for v in values:
            if v.lower() == f"{z_origin} 1":
                try:
                    set_choice(param, cv, v)
                    return v
                except Exception:  # noqa: BLE001
                    return None
        return None

    def _fit_wcs(self, setup, target, z_origin: str, preferred: str | None) -> str | None:
        """박스 점 선택지를 차례로 넣어 보며 실제 WCS가 목표 원점·축과 맞는 값을 찾는다.

        축 방향은 기본값(모델 방향)을 그대로 두고, 그래도 안 맞을 때만 '모델 방향' 후보로 바꿔 다시 찾는다.
        """
        if wcs_matches(*self._wcs(setup), target):
            return preferred or "(기본값)"
        found = self._try_box_points(setup, target, z_origin, preferred)
        if found:
            return found
        orient_param, orient_cv, orient = self._choice(setup.parameters.itemByName("wcs_orientation_mode"),
                                                       "wcs_orientation_mode")
        if self._set_choice(orient_param, orient_cv, [v for v in orient if "model" in v.lower()]):
            return self._try_box_points(setup, target, z_origin, preferred)
        return None

    def _create_cam_setups(self, occ, bodies_by_name, used, sheet_name_of, part_names_of, offsets,
                           thickness_mm_of, z_origin: str,
                           cam_type: str = "milling") -> tuple[int, list[str], list[str]]:
        cam = self._cam()
        # 밀링 = CNC 라우터, 절단(Jet) = 레이저·플라즈마·워터젯
        op_type = adsk.cam.OperationTypes.JetOperation if cam_type == "jet" else adsk.cam.OperationTypes.MillingOperation
        made, warnings, names = 0, [], []
        preferred: str | None = None
        for key in used:
            sheet_body = bodies_by_name.get(sheet_name_of[key])
            models = [b for n in part_names_of.get(key, []) if (b := bodies_by_name.get(n))]
            if sheet_body is None or not models:
                warnings.append(f"{sheet_name_of[key]}: 셋업에 넣을 바디를 찾지 못해 건너뜀")
                continue
            inp = cam.setups.createInput(op_type)
            inp.name = f"NestKit {sheet_name_of[key]}"
            # 루트에 만든 결과(부품 디자인 문서)는 어셈블리 문맥 변환 없이 그대로
            ctx = (lambda b: b.createForAssemblyContext(occ)) if occ is not None else (lambda b: b)
            inp.models = [ctx(m) for m in models]
            inp.stockMode = adsk.cam.SetupStockModes.SolidStock
            inp.stockSolids = [ctx(sheet_body)]
            # 원점 모드 = 스톡 박스 점 (거부되면 다음 후보, 다 거부되면 기본값 유지 후 아래에서 확인)
            mode_param, mode_cv, mode_values = self._choice(inp.parameters.itemByName("wcs_origin_mode"),
                                                            "wcs_origin_mode")
            log.info("원점 모드 지정: %r", self._set_choice(mode_param, mode_cv, stock_point_candidates(mode_values)))
            setup = cam.setups.add(inp)
            made += 1
            names.append(setup.name)

            target = sheet_origin_cm(offsets[key], thickness_mm_of(key[0]), z_origin)
            found = self._fit_wcs(setup, target, z_origin, preferred)
            if found:
                preferred = found if found != "(기본값)" else preferred
            else:
                log.warning("WCS 원점 자동 지정 실패: %s 목표=%s 현재=%s 모드값=%s",
                            setup.name, target, self._wcs(setup), mode_values)
                guess = self._guess_box_point(setup, z_origin)
                face = "윗면" if z_origin == "top" else "아랫면"
                if guess:
                    warnings.append(f"{setup.name}: 원점을 스톡 {face} 모서리('{guess}')로 넣었지만 확인하지 못했습니다 — "
                                    f"셋업 편집 > 원점에서 확인하세요")
                else:
                    warnings.append(f"{setup.name}: 원점을 자동 지정하지 못했습니다 — 셋업 편집 > 원점에서 "
                                    f"'스톡 박스 점'을 원판 {face} 모서리로 지정하세요")
        return made, warnings, names

    @staticmethod
    def _engrave_sketches(comp, data: dict, placements: list, used: list, offsets: dict, sheet_name_of: dict,
                          height_mm: float, on_sketch=None) -> tuple[int, int]:
        """원판마다 스케치 하나에 파트 번호 문자 (원판 윗면 Z0, 재료 안쪽 · CAM 각인용)."""
        from nestengine.labels import label_text, place_label

        parts = {p["id"]: p for p in data["parts"]}
        made = skipped = 0
        for key in used:
            sk = comp.sketches.add(comp.xYConstructionPlane)
            sk.name = f"파트 번호 {sheet_name_of[key]}"
            if on_sketch:
                on_sketch(sk)
            sk.isComputeDeferred = True
            texts = sk.sketchTexts
            ox = offsets[key]
            for pl in placements:
                if (pl["sheet_id"], pl["sheet_index"]) != key:
                    continue
                part = parts[pl["part_id"]]
                text = label_text(pl["part_id"], pl["instance"], int(part.get("quantity", 1)))
                inner = list(part.get("holes") or []) + [pk["ring"] for pk in part.get("pockets") or []]
                lab = place_label(part["outer"], inner, pl["rotation"], pl["x"] + ox, pl["y"],
                                  text, max_height=height_mm)
                if lab is None:
                    skipped += 1
                    continue
                hw, hh = lab["width"] / 2 * 1.05, lab["height"] / 2 * 1.2
                inp = texts.createInput3(f"'{text}'", adsk.core.ValueInput.createByReal(lab["height"] / 10.0))
                inp.setAsMultiLine(
                    adsk.core.Point3D.create((lab["cx"] - hw) / 10.0, (lab["cy"] - hh) / 10.0, 0),
                    adsk.core.Point3D.create((lab["cx"] + hw) / 10.0, (lab["cy"] + hh) / 10.0, 0),
                    adsk.core.HorizontalAlignments.CenterHorizontalAlignment,
                    adsk.core.VerticalAlignments.MiddleVerticalAlignment, 0)
                texts.add(inp)
                made += 1
            sk.isComputeDeferred = False
        return made, skipped

    @staticmethod
    def _remnant_cut_sketch(comp, cut: dict, sheet: dict, ox: float, sheet_name: str):
        """원판 윗면(Z0)에 잔재 절단선 스케치. right: 왼쪽에서 cut_at, top: 아래에서 cut_at (mm)."""
        w, h, c = float(sheet["width"]), float(sheet["height"]), float(cut["cut_at"])
        if cut["side"] == "right":
            a, b = (ox + c, 0.0), (ox + c, h)
        else:
            a, b = (ox, c), (ox + w, c)
        sk = comp.sketches.add(comp.xYConstructionPlane)
        sk.name = f"잔재 절단선 {sheet_name} ({cut['width']}x{cut['height']})"
        sk.sketchCurves.sketchLines.addByTwoPoints(adsk.core.Point3D.create(a[0] / 10.0, a[1] / 10.0, 0),
                                                   adsk.core.Point3D.create(b[0] / 10.0, b[1] / 10.0, 0))
        return sk

    @staticmethod
    def _common_cut_sketch(comp, path: dict, ox: float, sheet_name: str):
        """원판 윗면(Z0)에 공통선 절단 경로(공구 중심) 스케치 — CAM '트레이스'로 그대로 따라 자르게."""
        def p3(x, y):
            return adsk.core.Point3D.create((x + ox) / 10.0, y / 10.0, 0)

        sk = comp.sketches.add(comp.xYConstructionPlane)
        cut_m = path["after"] / 1000
        sk.name = f"공통선 절단 경로 {sheet_name} ({cut_m:.2f} m)"
        sk.isComputeDeferred = True
        lines = sk.sketchCurves.sketchLines
        for x0, y0, x1, y1 in path["lines"]:
            lines.addByTwoPoints(p3(x0, y0), p3(x1, y1))
        for ring in path["holes"]:
            n = len(ring)
            for i in range(n):
                (ax, ay), (bx, by) = ring[i], ring[(i + 1) % n]
                lines.addByTwoPoints(p3(ax, ay), p3(bx, by))
        sk.isComputeDeferred = False
        return sk

    @staticmethod
    def _sketch_ring(lines, pts) -> None:
        first = lines.addByTwoPoints(pts[0], pts[1])
        prev = first
        for q in pts[2:]:
            prev = lines.addByTwoPoints(prev.endSketchPoint, q)
        lines.addByTwoPoints(prev.endSketchPoint, first.startSketchPoint)

    @staticmethod
    def _placer(pl: dict, ox: float):
        import math

        r = math.radians(pl["rotation"])
        c, s = math.cos(r), math.sin(r)

        def place(ring):
            return [adsk.core.Point3D.create((px * c - py * s + pl["x"] + ox) / 10.0,
                                             (px * s + py * c + pl["y"]) / 10.0, 0)
                    for px, py in ring]
        return place

    @classmethod
    def _cut_pockets(cls, comp, part: dict, pl: dict, ox: float, body, name: str, warnings: list) -> list:
        """포켓: 윗면(Z0)에서 깊이만큼 아래로 잘라낸다. 포켓마다 스케치 + 잘라내기 — 실패한 포켓은 경고만."""
        made = []
        place = cls._placer(pl, ox)
        for k, pk in enumerate(part.get("pockets") or [], start=1):
            try:
                sk = comp.sketches.add(comp.xYConstructionPlane)
                sk.name = f"{name} 포켓{k} {float(pk['depth']):g}mm"
                sk.isComputeDeferred = True
                cls._sketch_ring(sk.sketchCurves.sketchLines, place(pk["ring"]))
                sk.isComputeDeferred = False
                made.append(sk)
                prof = max((sk.profiles.item(i) for i in range(sk.profiles.count)),
                           key=lambda pr: pr.areaProperties().area, default=None)
                if prof is None:
                    raise ValueError("닫힌 윤곽을 만들지 못했습니다")
                ext = comp.features.extrudeFeatures
                inp = ext.createInput(prof, adsk.fusion.FeatureOperations.CutFeatureOperation)
                inp.setOneSideExtent(
                    adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(float(pk["depth"]) / 10.0)),
                    adsk.fusion.ExtentDirections.NegativeExtentDirection)
                inp.participantBodies = [body]
                feat = ext.add(inp)
                feat.name = f"{name} 포켓{k}"
                made.append(feat)
            except Exception as e:  # noqa: BLE001 — 포켓 하나 실패해도 파트는 유지
                log.exception("포켓 실패: %s", name)
                warnings.append(f"{name}: 포켓{k}을 만들지 못했습니다 ({e})")
        return made

    @staticmethod
    def _extrude_part(comp, part: dict, pl: dict, ox: float, t_cm: float, name: str):
        """파일(DXF/SVG) 파트: 배치 위치에 윤곽을 스케치하고 원판 두께만큼 아래로 돌출."""
        import math

        r = math.radians(pl["rotation"])
        c, s = math.cos(r), math.sin(r)

        def place(ring):
            return [adsk.core.Point3D.create((px * c - py * s + pl["x"] + ox) / 10.0,
                                             (px * s + py * c + pl["y"]) / 10.0, 0)
                    for px, py in ring]

        sk = comp.sketches.add(comp.xYConstructionPlane)
        sk.name = name
        sk.isComputeDeferred = True
        lines = sk.sketchCurves.sketchLines
        for ring in [part["outer"]] + list(part.get("holes") or []):
            pts = place(ring)
            first = lines.addByTwoPoints(pts[0], pts[1])
            prev = first
            for q in pts[2:]:
                prev = lines.addByTwoPoints(prev.endSketchPoint, q)
            lines.addByTwoPoints(prev.endSketchPoint, first.startSketchPoint)
        sk.isComputeDeferred = False

        best, best_area = None, -1.0
        for prof in sk.profiles:  # 재료 영역 = 외곽 루프를 가진 가장 큰 프로파일
            bb = prof.boundingBox
            area = (bb.maxPoint.x - bb.minPoint.x) * (bb.maxPoint.y - bb.minPoint.y)
            if area > best_area:
                best, best_area = prof, area
        if best is None:
            raise ValueError(f"{name}: 닫힌 프로파일을 만들지 못했습니다")
        ext = comp.features.extrudeFeatures
        inp = ext.createInput(best, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        inp.setOneSideExtent(
            adsk.fusion.DistanceExtentDefinition.create(adsk.core.ValueInput.createByReal(t_cm)),
            adsk.fusion.ExtentDirections.NegativeExtentDirection)
        feat = ext.add(inp)
        if feat.bodies.count:
            feat.bodies.item(0).name = name
        return sk, feat
