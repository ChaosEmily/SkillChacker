from pathlib import Path
import package


def _make_clean_skill(tmp_path):
    d = tmp_path / "ok-skill"
    d.mkdir()
    (d / "SKILL.md").write_text("# ok", encoding="utf-8")
    (d / "main.py").write_text("import json\nprint('ok')\n", encoding="utf-8")
    (d / "README.md").write_text("Python 3.8+. OS: Windows.\n## 快速開始\n", encoding="utf-8")
    return d


def test_run_clean_skill_returns_zero(tmp_path):
    d = _make_clean_skill(tmp_path)
    rc = package.run(d, python_exe=None)
    assert rc == 0
    zips = list(tmp_path.glob("ok-skill_pack_*.zip"))
    assert len(zips) == 1


def test_run_skill_with_escape_ref_returns_nonzero(tmp_path):
    d = tmp_path / "bad-skill"
    d.mkdir()
    (d / "SKILL.md").write_text("# bad", encoding="utf-8")
    (d / "main.py").write_text("open(r'C:\\\\KE\\\\x.py')\n", encoding="utf-8")
    rc = package.run(d, python_exe=None)
    assert rc != 0
