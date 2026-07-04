import zipfile
from pathlib import Path
import pack_rules
import packer


def _make_skill(tmp_path):
    d = tmp_path / "demo-skill"
    (d / "templates").mkdir(parents=True)
    (d / "SKILL.md").write_text("# demo", encoding="utf-8")
    (d / "main.py").write_text("print('hi')", encoding="utf-8")
    (d / "templates" / "t.html").write_text("<h1>", encoding="utf-8")
    (d / "config.py").write_text("KEY='secret'", encoding="utf-8")
    (d / "config.example.py").write_text("KEY=''", encoding="utf-8")
    (d / "run.log").write_text("noise", encoding="utf-8")
    (d / "__pycache__").mkdir()
    (d / "__pycache__" / "main.cpython-38.pyc").write_text("x", encoding="utf-8")
    return d


def test_collect_includes_source_excludes_denylist(tmp_path):
    d = _make_skill(tmp_path)
    cfg = pack_rules.load_exclude_config(Path(__file__).parent / "pack-exclude.json")
    included, excluded = packer.collect_files(d, cfg)
    assert "SKILL.md" in included
    assert "main.py" in included
    assert "templates/t.html" in included
    assert "config.example.py" in included
    excluded_paths = [p for p, _ in excluded]
    assert "config.py" in excluded_paths
    assert "run.log" in excluded_paths
    assert "__pycache__/main.cpython-38.pyc" in excluded_paths


def test_build_pack_creates_zip_with_manifest_and_note(tmp_path):
    d = _make_skill(tmp_path)
    cfg = pack_rules.load_exclude_config(Path(__file__).parent / "pack-exclude.json")
    out = tmp_path / "out"
    out.mkdir()
    zip_path = packer.build_pack(d, out, cfg)
    assert zip_path.exists()
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
    assert "main.py" in names
    assert "config.py" not in names
    assert "_PACK_MANIFEST.txt" in names
    assert "解壓後上手.md" in names
