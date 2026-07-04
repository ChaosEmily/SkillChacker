import zipfile
from pathlib import Path
import verify_pack


def test_secret_scan_catches_common_keys(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "a.py").write_text("K = 'AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ0123456'\n", encoding="utf-8")
    (b / "b.txt").write_text("token ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789\n", encoding="utf-8")
    (b / "clean.py").write_text("x = 1\n", encoding="utf-8")
    hits = verify_pack.secret_scan(b)
    files = {h["file"] for h in hits}
    assert "a.py" in files
    assert "b.txt" in files
    assert "clean.py" not in files


def test_self_test_skipped_when_none(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "main.py").write_text("print('hi')\n", encoding="utf-8")
    res = verify_pack.run_self_tests(b, None)
    assert res["ran"] is False


def test_verify_ok_on_clean_zip(tmp_path):
    b = tmp_path / "demo"
    b.mkdir()
    (b / "main.py").write_text("import json\nprint('ok')\n", encoding="utf-8")
    zip_path = tmp_path / "demo.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.write(b / "main.py", "main.py")
    result = verify_pack.verify(zip_path, python_exe=None)
    assert result["ok"] is True
    assert result["closure"] == []
    assert result["secrets"] == []


def test_verify_fails_on_secret(tmp_path):
    b = tmp_path / "demo"
    b.mkdir()
    (b / "main.py").write_text("K='ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'\n", encoding="utf-8")
    zip_path = tmp_path / "demo.zip"
    with zipfile.ZipFile(zip_path, "w") as z:
        z.write(b / "main.py", "main.py")
    result = verify_pack.verify(zip_path, python_exe=None)
    assert result["ok"] is False
