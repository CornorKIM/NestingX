"""CAM 셋업 원점(WCS) 계산·선택 — adsk 무의존 (단위 테스트 대상).

Fusion CAM의 선택형 파라미터 값(내부 이름)은 공개 문서가 없고 버전마다 다를 수 있다.
그래서 실행 중에 getChoices()로 받은 목록에서 후보를 고르고, 실제로 만들어진
셋업의 workCoordinateSystem이 목표 원점과 맞는지 확인해 결정한다(bridge.py).
"""

from __future__ import annotations

Z_ORIGINS = ("top", "bottom")


def find_product(products, product_type: str):
    """문서의 제품(Design, CAM 등). 없으면 None.

    Fusion의 Products.itemByProductType은 제품이 없을 때 None이 아니라
    RuntimeError("failed to find product")를 낸다 — Manufacture를 한 번도 열지 않은 문서의 CAM.
    """
    try:
        return products.itemByProductType(product_type)
    except RuntimeError:
        return None


def sheet_origin_cm(offset_x_mm: float, thickness_mm: float, z_origin: str) -> tuple[float, float, float]:
    """원판 좌하단 모서리(X0, Y0)와 Z0(윗면 또는 아랫면) — Fusion 단위 cm.

    결과 원판은 X 방향으로 offset만큼 떨어져 있고, 두께는 z = −두께 ~ 0 에 놓인다.
    """
    if z_origin not in Z_ORIGINS:
        raise ValueError(f"알 수 없는 Z 원점: {z_origin}")
    z = 0.0 if z_origin == "top" else -thickness_mm / 10.0
    return (offset_x_mm / 10.0, 0.0, z)


def unquote(v: str) -> str:
    """getChoices()의 값 목록은 "'stockPoint'" 처럼 따옴표가 붙은 식(expression) 형태다 (nestkit.log 확인)."""
    v = str(v)
    return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == "'" else v


def choice_candidates(first: list[str], second: list[str]) -> list[str]:
    """getChoices()가 돌려준 두 목록을 모두 후보로 (따옴표 제거, 중복 제거).

    문서상 (names, values) 순서지만 실제 Fusion에서 화면 이름을 값으로 넣었다가
    'Invalid enumeration value'가 났다 — 어느 쪽이 내부 값인지 가정하지 않는다.
    문서상 값 목록(second)을 먼저 시도한다. 값은 "'bottom 1'" 처럼 따옴표가 붙어 오므로 벗겨서 쓴다
    (현재 값은 따옴표 없이 'top center' 로 읽힌다).
    """
    out: list[str] = []
    for v in list(second) + list(first):
        v = unquote(v)
        if v not in out:
            out.append(v)
    return out


def set_choice(param, cv, value: str) -> None:
    """선택형 파라미터 지정: 값(value)으로 넣어 보고, 거부되면 식(expression) "'값'" 으로 넣는다."""
    try:
        cv.value = value
        return
    except Exception:  # noqa: BLE001 — 'Invalid enumeration value' 등
        if param is None:
            raise
    param.expression = f"'{unquote(value)}'"


def first_accepted(candidates: list[str], setter) -> str | None:
    """후보를 차례로 setter에 넣어 Fusion이 받아들인 첫 값을 돌려준다 (거부되면 다음 후보)."""
    for v in candidates:
        try:
            setter(v)
        except Exception:  # noqa: BLE001 — Fusion: RuntimeError 'Invalid enumeration value' 등
            continue
        return v
    return None


def stock_point_candidates(values: list[str]) -> list[str]:
    """원점 모드 후보 중 '스톡 박스 점'으로 보이는 것 전부."""
    return [v for v in values if "stock" in v.lower() and ("point" in v.lower() or "box" in v.lower())]


def pick_stock_point_mode(values: list[str]) -> str | None:
    """원점 모드 선택지 중 '스톡 박스 점'에 해당하는 첫 값."""
    found = stock_point_candidates(values)
    return found[0] if found else None


def order_box_point_candidates(values: list[str], z_origin: str, preferred: str | None = None) -> list[str]:
    """박스 점 선택지를 시도 순서로 정렬 (전부 포함 — 실제 판정은 WCS 확인으로).

    원하는 면(top/bottom)을 먼저, 그중 모서리로 보이는 것(center가 아닌 것)을 먼저.
    preferred(앞 원판에서 맞았던 값)는 맨 앞.
    """
    face = z_origin.lower()

    def rank(v: str) -> tuple:
        low = v.lower()
        return (
            0 if v == preferred else 1,
            0 if face in low else 1,
            1 if "center" in low or "centre" in low or "middle" in low else 0,
        )

    return sorted(values, key=rank)


def _same_point(p, q, tol: float) -> bool:
    return all(abs(a - b) <= tol for a, b in zip(p, q))


def wcs_matches(origin, x_axis, y_axis, target, tol_cm: float = 1e-3) -> bool:
    """WCS 원점이 목표 점이고 X·Y축이 모델 X·Y와 같은 방향인지.

    target은 cm. Setup.workCoordinateSystem 은 문서 단위(mm)로 돌아오는 것이 확인돼
    (원판 1220×2440 윗면 중심이 (610, 1220, 0)) cm·mm 둘 다 맞춰 본다.
    """
    if not (_same_point(origin, target, tol_cm)
            or _same_point(origin, [t * 10.0 for t in target], tol_cm * 10.0)):
        return False
    return (abs(x_axis[0] - 1) < 1e-6 and abs(x_axis[1]) < 1e-6 and abs(x_axis[2]) < 1e-6
            and abs(y_axis[1] - 1) < 1e-6 and abs(y_axis[0]) < 1e-6 and abs(y_axis[2]) < 1e-6)
