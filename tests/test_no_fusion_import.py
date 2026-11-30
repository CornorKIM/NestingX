from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "nestengine"


def test_no_fusion_imports():
    sources = list(PKG.rglob("*.py"))
    assert sources, "nestengine package must exist"
    for src in sources:
        text = src.read_text(encoding="utf-8")
        assert "import adsk" not in text, f"{src.name} imports adsk"
        assert "from adsk" not in text, f"{src.name} imports adsk"
