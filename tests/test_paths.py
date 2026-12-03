"""NestKit 폴더는 모두 문서\\NestKit\\ 안에 — 예전 위치(문서 바로 아래)에 이미 있으면 그대로 쓴다."""

from demo import paths


def test_new_folders_go_inside_documents_nestkit(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "documents_dir", lambda: tmp_path)
    assert paths.nestkit_folder("NestKit 작업") == tmp_path / "NestKit" / "NestKit 작업"


def test_old_folder_directly_in_documents_is_still_used(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "documents_dir", lambda: tmp_path)
    (tmp_path / "NestKit 작업").mkdir()
    assert paths.nestkit_folder("NestKit 작업") == tmp_path / "NestKit 작업"


def test_new_place_wins_when_both_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "documents_dir", lambda: tmp_path)
    (tmp_path / "NestKit 작업").mkdir()
    (tmp_path / "NestKit" / "NestKit 작업").mkdir(parents=True)
    assert paths.nestkit_folder("NestKit 작업") == tmp_path / "NestKit" / "NestKit 작업"


def test_all_defaults_use_the_nestkit_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "documents_dir", lambda: tmp_path)
    from demo.jobs import default_jobs_dir
    from demo.server import default_export_dir
    from nestadmin.service import default_data_dir
    from nestadmin.share import default_share_dir

    for p in (default_jobs_dir(), default_export_dir(), default_data_dir(), default_share_dir()):
        assert p.parent == tmp_path / "NestKit"


def test_desktop_hub_folder_is_named_nestkit():
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import make_hub

    assert make_hub.HUB_NAME == "NestKit"
