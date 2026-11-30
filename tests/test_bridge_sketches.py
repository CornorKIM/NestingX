"""Fusion 브리지의 스케치 작성 코드 — 가짜 adsk 객체로 호출 내용만 확인 (Fusion 없이)."""

import importlib
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


class P3:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


@pytest.fixture()
def bridge(monkeypatch):
    adsk = types.ModuleType("adsk")
    core = types.ModuleType("adsk.core")
    core.Point3D = types.SimpleNamespace(create=lambda x, y, z: P3(x, y, z))
    core.ValueInput = types.SimpleNamespace(createByReal=lambda v: ("real", v))
    core.HorizontalAlignments = types.SimpleNamespace(CenterHorizontalAlignment="H-center")
    core.VerticalAlignments = types.SimpleNamespace(MiddleVerticalAlignment="V-middle")
    for name in ("Application", "CustomEventHandler", "Matrix3D", "Vector3D", "OrientedBoundingBox3D"):
        setattr(core, name, type(name, (), {}))
    fusion = types.ModuleType("adsk.fusion")
    cam = types.ModuleType("adsk.cam")
    adsk.core, adsk.fusion, adsk.cam = core, fusion, cam
    for k, v in {"adsk": adsk, "adsk.core": core, "adsk.fusion": fusion, "adsk.cam": cam}.items():
        monkeypatch.setitem(sys.modules, k, v)
    sys.modules.pop("nestfusion.bridge", None)
    mod = importlib.import_module("nestfusion.bridge")
    yield mod
    sys.modules.pop("nestfusion.bridge", None)


class FakeTextInput:
    def __init__(self, expr, height):
        self.expr, self.height, self.box = expr, height, None

    def setAsMultiLine(self, a, b, h, v, spacing):
        self.box = (a, b, h, v, spacing)
        return True


class FakeSketch:
    def __init__(self):
        self.name = ""
        self.isComputeDeferred = False
        self.lines = []
        self.added = []
        sk = self

        class Texts:
            def createInput3(self, expr, height):
                return FakeTextInput(expr, height)

            def add(self, inp):
                sk.added.append(inp)
                return inp

        class Lines:
            def addByTwoPoints(self, a, b):
                sk.lines.append((a, b))

        self.sketchTexts = Texts()
        self.sketchCurves = types.SimpleNamespace(sketchLines=Lines())


class FakeComp:
    def __init__(self):
        self.made = []
        self.xYConstructionPlane = "XY"
        comp = self

        class Sketches:
            def add(self, plane):
                sk = FakeSketch()
                comp.made.append(sk)
                return sk

        self.sketches = Sketches()


RECT = [[0, 0], [200, 0], [200, 100], [0, 100]]


def test_engrave_one_sketch_per_sheet_with_texts(bridge):
    data = {"parts": [{"id": "브래킷", "outer": RECT, "quantity": 2}, {"id": "점", "outer": [[0, 0], [2, 0], [2, 2], [0, 2]]}]}
    placements = [
        {"part_id": "브래킷", "instance": 0, "sheet_id": "S", "sheet_index": 0, "x": 10, "y": 10, "rotation": 0},
        {"part_id": "브래킷", "instance": 1, "sheet_id": "S", "sheet_index": 1, "x": 10, "y": 10, "rotation": 90},
        {"part_id": "점", "instance": 0, "sheet_id": "S", "sheet_index": 0, "x": 300, "y": 10, "rotation": 0},
    ]
    used = [("S", 0), ("S", 1)]
    comp = FakeComp()
    made, skipped = bridge.FusionBridge._engrave_sketches(
        comp, data, placements, used, {("S", 0): 0.0, ("S", 1): 1050.0},
        {("S", 0): "원판 S-1", ("S", 1): "원판 S-2"}, 10.0)
    assert (made, skipped) == (2, 1)                                    # 2mm 파트는 생략
    assert [sk.name for sk in comp.made] == ["파트 번호 원판 S-1", "파트 번호 원판 S-2"]
    t0 = comp.made[0].added[0]
    assert t0.expr == "'브래킷-1'" and t0.height == ("real", 1.0)        # 10mm = 1.0cm
    a, b, h, v, _ = t0.box
    assert (h, v) == ("H-center", "V-middle")
    assert abs((a.x + b.x) / 2 - 11.0) < 1e-6 and abs((a.y + b.y) / 2 - 6.0) < 1e-6   # 파트 가운데 (110, 60)mm
    t1 = comp.made[1].added[0]
    c1 = (t1.box[0].x + t1.box[1].x) / 2
    assert t1.expr == "'브래킷-2'" and abs(c1 - 101.0) < 1e-6           # 90° 회전 후 x 960~1060mm 의 가운데
    assert all(not sk.isComputeDeferred for sk in comp.made)


def test_remnant_cut_line(bridge):
    comp = FakeComp()
    bridge.FusionBridge._remnant_cut_sketch(comp, {"side": "right", "cut_at": 400, "width": 600, "height": 500},
                                            {"width": 1000, "height": 500}, 1050.0, "원판 S-2")
    sk = comp.made[0]
    (a, b), = sk.lines
    assert (a.x, a.y, b.x, b.y) == (145.0, 0.0, 145.0, 50.0)            # (1050+400)mm → 145cm
    assert sk.name == "잔재 절단선 원판 S-2 (600x500)"
    comp2 = FakeComp()
    bridge.FusionBridge._remnant_cut_sketch(comp2, {"side": "top", "cut_at": 300, "width": 1000, "height": 200},
                                            {"width": 1000, "height": 500}, 0.0, "원판 S-1")
    (a, b), = comp2.made[0].lines
    assert (a.x, a.y, b.x, b.y) == (0.0, 30.0, 100.0, 30.0)


# ---------------- D3 스케치 프로파일 입력 ----------------
class FakeEval:
    def __init__(self, pts):
        self.pts = pts

    def getParameterExtents(self):
        return True, 0.0, 1.0

    def getStrokes(self, p0, p1, tol):
        return True, [P3(*p) for p in self.pts]


def _curve(*pts):
    return types.SimpleNamespace(geometry=types.SimpleNamespace(evaluator=FakeEval(list(pts))))


def _loop(is_outer, *curves):
    return types.SimpleNamespace(isOuter=is_outer, profileCurves=list(curves))


def _rect_curves(x0, y0, x1, y1, z=0.0):  # cm, 일부 조각은 거꾸로
    return [_curve((x0, y0, z), (x1, y0, z)), _curve((x1, y1, z), (x1, y0, z)),
            _curve((x1, y1, z), (x0, y1, z)), _curve((x0, y1, z), (x0, y0, z))]


class FakeSk:
    def __init__(self, name, profiles=()):
        self.name = name
        self.profiles = list(profiles)

    def modelToSketchSpace(self, p):  # 모델 공간 → 스케치 공간: x를 100cm 당기고 z를 0으로
        return P3(p.x - 100.0, p.y, 0.0)


def _profile(sk, *loops):
    return types.SimpleNamespace(parentSketch=sk, profileLoops=list(loops))


def _call_sketch_parts(bridge, profiles, sketches):
    fb = bridge.FusionBridge.__new__(bridge.FusionBridge)
    return bridge.FusionBridge._sketch_parts(fb, profiles, sketches)


def test_selected_profile_becomes_part_with_hole(bridge):
    sk = FakeSk("스케치1")
    hole = _curve((4, 4, 0), (6, 4, 0), (6, 6, 0), (4, 6, 0), (4, 4, 0))   # 닫힌 곡선 하나
    prof = _profile(sk, _loop(True, *_rect_curves(1, 1, 21, 11)), _loop(False, hole))
    parts, warnings = _call_sketch_parts(bridge, [prof], [])
    assert warnings == []
    (p,) = parts
    assert p["id"] == "스케치1-1" and p["source"] == {"kind": "sketch", "sketch": "스케치1"}
    xs = [q[0] for q in p["outer"]]
    ys = [q[1] for q in p["outer"]]
    assert (min(xs), max(xs), min(ys), max(ys)) == (0, 200, 0, 100)   # cm → mm, 왼쪽 아래 0
    assert len(p["holes"]) == 1 and min(q[0] for q in p["holes"][0]) == 30


def test_whole_sketch_skips_region_that_fills_a_hole(bridge):
    sk = FakeSk("판")
    ring = _profile(sk, _loop(True, *_rect_curves(0, 0, 10, 10)), _loop(False, *_rect_curves(3, 3, 7, 7)))
    disk = _profile(sk, _loop(True, *_rect_curves(3, 3, 7, 7)))
    other = _profile(sk, _loop(True, *_rect_curves(20, 0, 24, 4)))
    sk.profiles = [ring, disk, other]
    parts, warnings = _call_sketch_parts(bridge, [], [sk])
    assert [p["id"] for p in parts] == ["판-1", "판-2"] and warnings == []
    assert len(parts[0]["holes"]) == 1 and parts[1]["holes"] == []


def test_model_space_curves_are_converted(bridge):
    sk = FakeSk("기울어진 스케치")
    prof = _profile(sk, _loop(True, *_rect_curves(101, 0, 111, 5, z=3.0)))   # z≠0 → 모델 공간으로 온 것
    parts, _ = _call_sketch_parts(bridge, [prof], [])
    xs = [q[0] for q in parts[0]["outer"]]
    assert (min(xs), max(xs)) == (0, 100)


def test_broken_profile_is_reported_not_fatal(bridge):
    sk = FakeSk("깨진")
    bad = _profile(sk, _loop(True, _curve((0, 0, 0), (1, 0, 0)), _curve((5, 5, 0), (6, 6, 0))))
    good = _profile(sk, _loop(True, *_rect_curves(0, 0, 2, 2)))
    parts, warnings = _call_sketch_parts(bridge, [bad, good], [])
    assert len(parts) == 1 and len(warnings) == 1 and "이어지지" in warnings[0]


# ---------------- A2 부품 디자인 문서 · D1 적용 되돌리기 ----------------
class FakeAttrs:
    store: list = []   # (그룹, 이름, 값, 부모) — 문서 전체에서 공유

    def __init__(self, owner):
        self.owner = owner

    def add(self, group, name, value):
        FakeAttrs.store.append([group, name, value, self.owner])

    def itemByName(self, group, name):
        for rec in FakeAttrs.store:
            if rec[:2] == [group, name] and rec[3] is self.owner:
                return types.SimpleNamespace(value=rec[2], deleteMe=lambda r=rec: FakeAttrs.store.remove(r))
        return None


class FakeEntity:
    def __init__(self, kind, name="", log=None):
        self.objectType = f"adsk::fusion::{kind}"
        self.name = name
        self.isValid = True
        self.attributes = FakeAttrs(self)
        self.log = log
        self.isSelectable = True
        self.opacity = 1.0

    def deleteMe(self):
        self.isValid = False
        if self.log is not None:
            self.log.append((self.objectType.split("::")[-1], self.name))
        return True


class FakeRoot:
    def __init__(self, deleted, part_doc):
        self.deleted = deleted
        self.bodies = []
        root = self

        class Bodies:
            def add(self, tmp, base=None):
                b = FakeEntity("BRepBody", log=deleted)
                root.bodies.append(b)
                return b

        class Occs:
            def addNewComponent(self, m):
                if part_doc:
                    raise RuntimeError("3 : Failed to create component: 부품 디자인 문서는 하나의 구성요소만 포함할 수 있습니다.")
                occ = FakeEntity("Occurrence", log=deleted)
                occ.component = FakeRoot(deleted, False)
                root.occ = occ
                return occ

        self.bRepBodies = Bodies()
        self.occurrences = Occs()
        self.name = "root"


class FakeDesign:
    def __init__(self, part_doc):
        self.deleted = []
        self.rootComponent = FakeRoot(self.deleted, part_doc)
        self.designType = "direct"
        self.attributes = FakeAttrs(self)

    def findAttributes(self, group, name):
        return [types.SimpleNamespace(value=r[2], parent=r[3]) for r in FakeAttrs.store
                if r[:2] == [group, name] and getattr(r[3], "isValid", True)]


def _apply_bridge(bridge, design):
    core = sys.modules["adsk.core"]
    core.Matrix3D = types.SimpleNamespace(create=lambda: "M")
    core.Vector3D = types.SimpleNamespace(create=lambda *a: a)
    core.OrientedBoundingBox3D = types.SimpleNamespace(create=lambda *a: a)
    fusion = sys.modules["adsk.fusion"]
    fusion.TemporaryBRepManager = types.SimpleNamespace(get=lambda: types.SimpleNamespace(createBox=lambda obb: "box"))
    fusion.DesignTypes = types.SimpleNamespace(ParametricDesignType="parametric")
    fb = bridge.FusionBridge.__new__(bridge.FusionBridge)
    fb.counter = 0
    fb._design = lambda: design
    fb._is_part_design = lambda d: False          # 오래된 Fusion: 속성이 없어 추가 시 오류로 판단

    def extrude(comp, part, pl, ox, t_cm, name):
        sk = FakeEntity("Sketch", name, design.deleted)
        feat = FakeEntity("ExtrudeFeature", name, design.deleted)
        body = FakeEntity("BRepBody", name, design.deleted)
        feat.bodies = types.SimpleNamespace(count=1, item=lambda i: body)
        return sk, feat
    fb._extrude_part = extrude
    return fb


DATA = {"parts": [{"id": "P", "outer": RECT, "quantity": 1}],
        "sheets": [{"id": "S", "width": 1000, "height": 500, "count": 1}]}
RESULT = {"placements": [{"part_id": "P", "instance": 0, "sheet_id": "S", "sheet_index": 0,
                          "x": 10, "y": 10, "rotation": 0}], "unplaced": []}


def test_part_document_builds_in_root_and_undo_removes_latest(bridge):
    FakeAttrs.store = []
    design = FakeDesign(part_doc=True)
    fb = _apply_bridge(bridge, design)
    r1 = fb._apply(DATA, RESULT, 15.0, {})
    assert "루트 컴포넌트" in r1["message"]
    sheet = design.rootComponent.bodies[0]
    assert sheet.opacity == bridge.SHEET_OPACITY and not sheet.isSelectable
    fb._apply(DATA, RESULT, 15.0, {})
    ids = sorted({r[2] for r in FakeAttrs.store})
    assert len(ids) == 2 and len(FakeAttrs.store) == 6        # 적용마다 원판 바디 + 파트 스케치·돌출
    out = fb._undo_apply()
    assert out["remaining"] == 1 and "항목 3개" in out["message"]
    # 피처 → 바디 → 스케치 순서, 두 번째 적용 것만
    assert [k for k, _ in design.deleted] == ["ExtrudeFeature", "BRepBody", "Sketch"]
    assert all(r[2] == ids[0] for r in FakeAttrs.store if r[3].isValid)
    fb._undo_apply()
    with pytest.raises(ValueError):
        fb._undo_apply()


def test_assembly_document_tags_component_only(bridge):
    FakeAttrs.store = []
    design = FakeDesign(part_doc=False)
    fb = _apply_bridge(bridge, design)
    r = fb._apply(DATA, RESULT, 15.0, {})
    assert "'Nest Result'" in r["message"]
    assert [rec[3].objectType for rec in FakeAttrs.store] == ["adsk::fusion::Occurrence"]
    fb._undo_apply()
    assert design.deleted == [("Occurrence", "")]


def test_common_cut_sketch(bridge):
    comp = FakeComp()
    path = {"lines": [[-3, -3, 209, -3], [103, -3, 103, 53]], "holes": [[[40, 10], [60, 10], [60, 40]]],
            "after": 1234.5}
    sk = bridge.FusionBridge._common_cut_sketch(comp, path, 1050.0, "원판 S-2")
    assert sk.name == "공통선 절단 경로 원판 S-2 (1.23 m)"
    assert len(sk.lines) == 2 + 3
    a, b = sk.lines[1]
    assert (a.x, a.y, b.x, b.y) == (115.3, -0.3, 115.3, 5.3)            # (1050+103)mm → 115.3cm


def test_cut_pockets(bridge):
    fusion = sys.modules["adsk.fusion"]
    fusion.FeatureOperations = types.SimpleNamespace(CutFeatureOperation="cut")
    fusion.DistanceExtentDefinition = types.SimpleNamespace(create=lambda v: ("dist", v))
    fusion.ExtentDirections = types.SimpleNamespace(NegativeExtentDirection="neg")
    adds = []

    class Inp:
        def __init__(self, prof, op):
            self.prof, self.op, self.participantBodies = prof, op, None

        def setOneSideExtent(self, ext, direction):
            self.ext = (ext, direction)

    class Ext:
        def createInput(self, prof, op):
            return Inp(prof, op)

        def add(self, inp):
            adds.append(inp)
            return types.SimpleNamespace(name="", objectType="adsk::fusion::ExtrudeFeature")

    comp = FakeComp()
    comp.features = types.SimpleNamespace(extrudeFeatures=Ext())
    orig_add = comp.sketches.add

    def add(plane):
        sk = orig_add(plane)
        prof = types.SimpleNamespace(areaProperties=lambda: types.SimpleNamespace(area=1.0))
        sk.profiles = types.SimpleNamespace(count=1, item=lambda i: prof)
        return sk
    comp.sketches.add = add

    class Lines:  # 이어 그리기(endSketchPoint)를 흉내
        def __init__(self, store):
            self.store = store

        def addByTwoPoints(self, a, b):
            self.store.append((a, b))
            return types.SimpleNamespace(endSketchPoint=b, startSketchPoint=a)

    part = {"pockets": [{"ring": RECT, "depth": 2.5}, {"ring": RECT, "depth": 4}]}
    warnings = []
    body = object()
    orig_sk_add = comp.sketches.add

    def add2(plane):
        sk = orig_sk_add(plane)
        sk.sketchCurves = types.SimpleNamespace(sketchLines=Lines(sk.lines))
        return sk
    comp.sketches.add = add2
    made = bridge.FusionBridge._cut_pockets(comp, part, {"x": 10, "y": 20, "rotation": 0}, 0.0, body, "P#0", warnings)
    assert warnings == [] and len(made) == 4 and len(adds) == 2
    assert comp.made[0].name == "P#0 포켓1 2.5mm" and len(comp.made[0].lines) == 4
    assert adds[0].op == "cut" and adds[0].participantBodies == [body]
    assert adds[0].ext == (("dist", ("real", 0.25)), "neg") and adds[1].ext[0][1] == ("real", 0.4)


# ---- Fusion에서 원본 선택 (/api/fusion/select) ----
class _Sel:
    def __init__(self):
        self.items = []

    def clear(self):
        self.items = []

    def add(self, ent):
        self.items.append(ent)


def _select_bridge(bridge, monkeypatch, comps, tokens=None):
    """가짜 디자인: comps = [[FakeSk, ...], ...] (컴포넌트별 스케치), tokens = {토큰: 엔티티}."""
    fusion = sys.modules["adsk.fusion"]
    monkeypatch.setattr(fusion, "Sketch", types.SimpleNamespace(cast=lambda e: e if isinstance(e, FakeSk) else None),
                        raising=False)
    monkeypatch.setattr(fusion, "BRepBody", types.SimpleNamespace(cast=lambda e: None), raising=False)
    sel = _Sel()
    app = types.SimpleNamespace(userInterface=types.SimpleNamespace(activeSelections=sel))
    fb = bridge.FusionBridge(app, runner=None)

    def by_name(sketches):
        return lambda name: next((s for s in sketches if s.name == name), None)

    design = types.SimpleNamespace(
        allComponents=[types.SimpleNamespace(sketches=types.SimpleNamespace(itemByName=by_name(s))) for s in comps],
        findEntityByToken=lambda t: [(tokens or {})[t]] if t in (tokens or {}) else [])
    fb._design = lambda: design
    return fb, sel


def test_sketch_part_source_keeps_token(bridge):
    sk = FakeSk("Sketch1", [])
    sk.entityToken = "tok-A"
    sk.profiles = [_profile(sk, _loop(True, *_rect_curves(100, 0, 110, 5)))]
    parts, _ = _call_sketch_parts(bridge, [], [sk])
    assert parts[0]["source"] == {"kind": "sketch", "sketch": "Sketch1", "token": "tok-A"}


def test_select_sketch_by_token_not_first_same_name(bridge, monkeypatch):
    root_sk, sub_sk = FakeSk("Sketch1"), FakeSk("Sketch1")
    fb, sel = _select_bridge(bridge, monkeypatch, [[root_sk], [sub_sk]], {"tok-B": sub_sk})
    assert fb._select({"kind": "sketch", "sketch": "Sketch1", "token": "tok-B"}) == {"selected": 1}
    assert sel.items == [sub_sk]


def test_select_sketch_ambiguous_name_without_token_selects_nothing(bridge, monkeypatch):
    fb, sel = _select_bridge(bridge, monkeypatch, [[FakeSk("Sketch1")], [FakeSk("Sketch1")]])
    assert fb._select({"kind": "sketch", "sketch": "Sketch1"}) == {"selected": 0}
    assert sel.items == []


def test_select_sketch_unique_name_fallback(bridge, monkeypatch):
    only = FakeSk("Plate")
    fb, sel = _select_bridge(bridge, monkeypatch, [[FakeSk("Sketch1")], [only]])
    assert fb._select({"kind": "sketch", "sketch": "Plate"}) == {"selected": 1}
    assert sel.items == [only]


def test_select_none_clears_selection(bridge, monkeypatch):
    fb, sel = _select_bridge(bridge, monkeypatch, [])
    sel.items = ["old"]
    assert fb._select(None) == {"selected": 0}
    assert sel.items == []


def test_body_keys_differ_between_addin_sessions(bridge):
    """Fusion을 다시 켜도 예전 작업 파일의 키(b1…)가 새 바디를 가리키면 안 된다."""
    a = bridge.FusionBridge(types.SimpleNamespace(), runner=None)
    b = bridge.FusionBridge(types.SimpleNamespace(), runner=None)
    assert a._new_key() != b._new_key()
    assert a._new_key() != a._new_key()


class FakeBody:
    def __init__(self, name):
        self.name = name
        self.isValid = True


def test_select_component_body_uses_assembly_token(bridge, monkeypatch):
    """컴포넌트 안 바디: 원본(native)은 Fusion이 선택을 거부 → 어셈블리 문맥 토큰으로 찾은 것을 선택."""
    native, proxy = FakeBody("부품A바디"), FakeBody("부품A바디")
    fb, sel = _select_bridge(bridge, monkeypatch, [], {"tok-native": native, "tok-proxy": proxy})
    monkeypatch.setattr(sys.modules["adsk.fusion"], "BRepBody",
                        types.SimpleNamespace(cast=lambda e: e if isinstance(e, FakeBody) else None), raising=False)
    src = {"kind": "fusion", "key": "old-session-key", "token": "tok-native", "select_token": "tok-proxy"}
    assert fb._select(src) == {"selected": 1}
    assert sel.items == [proxy]
