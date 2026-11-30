from pytest import approx

from nestengine.clipper_util import area_of, intersection
from nestengine.geometry import bbox, translate
from nestengine.nfp import NfpCache, ifp_rect, ifp_ring, nfp

FIX = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
MOV = [(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)]


def test_nfp_squares_bbox():
    assert bbox(nfp(FIX, MOV)[0]) == approx((-2, -2, 4, 4))


def test_nfp_touching_not_overlapping():
    ring = nfp(FIX, MOV)[0]
    minx, miny, maxx, maxy = bbox(ring)
    for ox, oy in [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)]:
        moved = translate(MOV, ox, oy)
        assert abs(area_of(intersection([FIX], [moved]))) < 1e-3


def test_ifp_rect_basic():
    assert bbox(ifp_rect(100, 100, 0, MOV)) == approx((0, 0, 98, 98))


def test_ifp_rect_with_inset():
    assert bbox(ifp_rect(100, 100, 10, MOV)) == approx((10, 10, 88, 88))


def test_ifp_exact_fit():
    big = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    ring = ifp_rect(100, 100, 0, big)
    assert ring is not None
    assert bbox(ring) == approx((0, 0, 0, 0))


def test_ifp_too_big_none():
    assert ifp_rect(100, 100, 0, [(0, 0), (101, 0), (101, 10), (0, 10)]) is None


def test_ifp_ring_square():
    container = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    moving = [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)]
    region = ifp_ring(container, moving)
    assert region
    minx, miny, maxx, maxy = bbox(region[0])
    assert (minx, miny, maxx, maxy) == approx((0, 0, 80, 80), abs=0.01)


def test_cache_compute_once():
    cache = NfpCache()
    calls = {"n": 0}

    def compute():
        calls["n"] += 1
        return [list(FIX)]

    a = cache.get(("nfp", "a", 0.0, "b", 0.0), compute)
    b = cache.get(("nfp", "a", 0.0, "b", 0.0), compute)
    assert calls["n"] == 1 and a == b
    assert cache.hits == 1 and cache.misses == 1
