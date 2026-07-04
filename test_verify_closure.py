from pathlib import Path
import verify_pack


def test_extract_references_finds_each_kind():
    text = (
        "import helper\n"
        "subprocess.run(['rebuild.py', '--apply'])\n"
        "open('templates/t.html')\n"
        "open(r'C:\\\\KE\\\\shared\\\\x.py')\n"
    )
    refs = verify_pack.extract_references(text)
    assert "helper" in refs["imports"]
    assert "rebuild.py" in refs["subprocess_py"]
    assert "templates/t.html" in refs["assets"]
    assert any("C:\\KE" in p for p in refs["abs_paths"])


def test_closure_flags_escape_and_missing(tmp_path):
    b = tmp_path / "bundle"
    (b / "templates").mkdir(parents=True)
    (b / "main.py").write_text(
        "import helper\n"
        "subprocess.run(['rebuild.py'])\n"        # rebuild.py absent -> missing
        "open('templates/t.html')\n"              # present -> ok
        "open(r'D:\\\\other\\\\z.py')\n",          # absolute -> escape
        encoding="utf-8",
    )
    (b / "helper.py").write_text("x = 1", encoding="utf-8")
    (b / "templates" / "t.html").write_text("<h1>", encoding="utf-8")
    violations = verify_pack.closure_check(b)
    kinds = {(v["kind"], v["ref"]) for v in violations}
    assert ("missing", "rebuild.py") in kinds
    assert any(k == "escape" for k, _ in kinds)
    assert not any(v["ref"] == "templates/t.html" for v in violations)


def test_closure_clean_bundle_has_no_violations(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "main.py").write_text("import json\nprint('ok')\n", encoding="utf-8")
    assert verify_pack.closure_check(b) == []


def test_abs_path_ignores_web_routes_and_xpath():
    text = (
        'app.route("/submit")\n'
        'driver.find_element("//button")\n'
        'requests.get("/api/v1/users")\n'
    )
    refs = verify_pack.extract_references(text)
    assert refs["abs_paths"] == set()


def test_abs_path_still_flags_real_fs_roots():
    text = (
        "open('/home/user/x.py')\n"
        "open(r'C:\\\\KE\\\\y.py')\n"
    )
    refs = verify_pack.extract_references(text)
    assert any("/home/user/x.py" in p for p in refs["abs_paths"])
    assert any("C:\\KE" in p for p in refs["abs_paths"])


def test_closure_does_not_flag_web_route_as_escape(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "main.py").write_text('app.route("/submit")\n', encoding="utf-8")
    violations = verify_pack.closure_check(b)
    assert not any(v["kind"] == "escape" for v in violations)


def test_closure_js_import_not_flagged_as_missing(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "app.js").write_text(
        'import React from "react"\nconst x = require("./util")\n',
        encoding="utf-8",
    )
    violations = verify_pack.closure_check(b)
    assert not any(v["kind"] == "missing" and v["ref"] == "React" for v in violations)
