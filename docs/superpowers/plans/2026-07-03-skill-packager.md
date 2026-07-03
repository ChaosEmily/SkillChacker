# Skill Packager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend SkillChecker with a denylist-based packager and a clean-room verifier so code-heavy skills can be bundled and moved to another computer without missing files or leaking secrets.

**Architecture:** Three new Python modules (`packer.py`, `verify_pack.py`, `package.py`) plus a config file (`pack-exclude.json`). `packer.py` copies the whole skill folder minus a denylist and zips it. `verify_pack.py` unzips to a temp dir and runs three gates (closure check, secret scan, optional self-test). `package.py` orchestrates `checker.py` → `packer.py` → `verify_pack.py` via subprocess. `checker.py` and existing `checklist.json` entries are untouched.

**Tech Stack:** Python 3.8+ stdlib (`pathlib`, `fnmatch`, `zipfile`, `shutil`, `subprocess`, `re`, `json`, `tempfile`), `pytest` for tests.

## Global Constraints

- Platform: Windows. Real Python is `C:\Users\USER\AppData\Local\Python\bin\python.exe` (bare `python` is a Store stub and fails). Run tests with that exe or `py -3`.
- Python floor: 3.8+ (matches existing `checker.py`).
- Stdlib only for runtime code; `pytest` is a dev/test dependency only.
- Do NOT modify `checker.py` or existing entries in `checklist.json`.
- All file paths inside manifests/reports use POSIX-style forward slashes (relative to skill root) for cross-machine stability.
- Zip name format: `<skillfolder>_pack_YYYY-MM-DD.zip`.
- Verify gates: closure violation OR secret hit → exit non-zero (fatal). Self-test failure → warning only (may lack credentials), exit stays zero.
- Keep each module under ~200 lines; one responsibility each.

---

### Task 1: Exclude config + matching logic

**Files:**
- Create: `pack-exclude.json`
- Create: `pack_rules.py`
- Test: `test_pack_rules.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `load_exclude_config(config_path: Path) -> dict` → `{"exclude_globs": list[str], "keep_globs": list[str]}`
  - `should_exclude(rel_path: str, cfg: dict) -> bool` — rel_path is POSIX-style relative path; True if it matches any exclude glob AND no keep glob.

- [ ] **Step 1: Write the failing test**

```python
# test_pack_rules.py
from pathlib import Path
import json
import pack_rules


def _cfg():
    return {
        "exclude_globs": ["**/__pycache__/**", "**/*.pyc", "config.py", "**/*.log", "**/*.pre-*"],
        "keep_globs": ["**/*.example*", "config.example.py"],
    }


def test_excludes_pyc_and_config():
    cfg = _cfg()
    assert pack_rules.should_exclude("foo/__pycache__/bar.pyc", cfg) is True
    assert pack_rules.should_exclude("config.py", cfg) is True
    assert pack_rules.should_exclude("run.log", cfg) is True


def test_keeps_example_even_if_named_like_config():
    cfg = _cfg()
    # config.example.py matches nothing in exclude, must be kept
    assert pack_rules.should_exclude("config.example.py", cfg) is False


def test_keeps_normal_source():
    cfg = _cfg()
    assert pack_rules.should_exclude("packer.py", cfg) is False
    assert pack_rules.should_exclude("templates/detail.html.j2", cfg) is False


def test_load_config_reads_both_lists(tmp_path):
    p = tmp_path / "pack-exclude.json"
    p.write_text(json.dumps({"exclude_globs": ["*.log"], "keep_globs": ["*.example*"]}), encoding="utf-8")
    cfg = pack_rules.load_exclude_config(p)
    assert cfg["exclude_globs"] == ["*.log"]
    assert cfg["keep_globs"] == ["*.example*"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3 -m pytest test_pack_rules.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pack_rules'`

- [ ] **Step 3: Write `pack-exclude.json`**

```json
{
  "exclude_globs": [
    "**/.git/**",
    "**/__pycache__/**",
    "**/*.pyc",
    "**/.pytest_cache/**",
    "**/*.pre-*",
    "config.py",
    ".env",
    "**/*api_key*",
    "**/.credentials*",
    "wp_session.json",
    "**/*_state.json",
    "**/*-results.json",
    "**/*.log",
    "skill-check-report.md",
    "skill-check-results.json"
  ],
  "keep_globs": [
    "**/*.example*",
    "config.example.py"
  ]
}
```

- [ ] **Step 4: Write minimal implementation**

```python
# pack_rules.py
"""Denylist matching for the skill packager."""
import json
from fnmatch import fnmatch
from pathlib import Path


def load_exclude_config(config_path: Path) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {
        "exclude_globs": list(data.get("exclude_globs", [])),
        "keep_globs": list(data.get("keep_globs", [])),
    }


def _matches_any(rel_path: str, globs: list) -> bool:
    # Match against the full relative path and the bare filename so patterns
    # like "config.py" hit a top-level file and "**/*.pyc" hits nested ones.
    name = rel_path.rsplit("/", 1)[-1]
    for g in globs:
        if fnmatch(rel_path, g) or fnmatch(name, g):
            return True
    return False


def should_exclude(rel_path: str, cfg: dict) -> bool:
    if _matches_any(rel_path, cfg["keep_globs"]):
        return False
    return _matches_any(rel_path, cfg["exclude_globs"])
```

- [ ] **Step 5: Run test to verify it passes**

Run: `py -3 -m pytest test_pack_rules.py -v`
Expected: PASS (4 tests)

- [ ] **Step 6: Commit**

```bash
git add pack-exclude.json pack_rules.py test_pack_rules.py
git commit -m "feat: add denylist config and matching for packager"
```

---

### Task 2: Packer — collect, manifest, restore note, zip

**Files:**
- Create: `packer.py`
- Test: `test_packer.py`

**Interfaces:**
- Consumes: `pack_rules.load_exclude_config`, `pack_rules.should_exclude`.
- Produces:
  - `collect_files(skill_dir: Path, cfg: dict) -> tuple[list, list]` → `(included, excluded)` where `included` is `list[str]` of POSIX rel paths and `excluded` is `list[tuple[str, str]]` of `(rel_path, reason)`.
  - `build_pack(skill_dir: Path, out_dir: Path, cfg: dict) -> Path` → returns the created zip Path. Zip contains all included files at their rel paths, plus `_PACK_MANIFEST.txt` and `解壓後上手.md` at the root.

- [ ] **Step 1: Write the failing test**

```python
# test_packer.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3 -m pytest test_packer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'packer'`

- [ ] **Step 3: Write minimal implementation**

```python
# packer.py
"""Denylist packager: whole folder minus excludes -> zip."""
import sys
import zipfile
from datetime import date
from pathlib import Path

import pack_rules

RESTORE_NOTE = """# 解壓後上手

這是打包搬機用的檔案。到新電腦後：

1. **補回被剔除的檔**（這些故意沒打包）：
   - `config.py` → 照 `config.example.py` 複製一份、填入你的帳密。
   - 其他 `.env` / 憑證檔同理。
2. **確認執行環境**：本 skill 需要 Python 3.8+（或 skill README 指定的版本）。
   Windows 上裸 `python` 可能是商店假捷徑，請用實際安裝的 python 全路徑。
3. **路徑/使用者名**：若程式或文件內有寫死的 `C:\\Users\\<名字>` 或磁碟路徑，
   換成新電腦的對應路徑。

打包收/剔明細見 `_PACK_MANIFEST.txt`。
"""


def collect_files(skill_dir: Path, cfg: dict):
    included = []
    excluded = []
    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(skill_dir).as_posix()
        if pack_rules.should_exclude(rel, cfg):
            excluded.append((rel, "matched exclude rule"))
        else:
            included.append(rel)
    return included, excluded


def _manifest_text(skill_dir: Path, included, excluded) -> str:
    lines = [f"# 打包清單 — {skill_dir.name} — {date.today().isoformat()}", ""]
    lines.append(f"## 收進包裡（{len(included)}）")
    lines += [f"  {p}" for p in included]
    lines.append("")
    lines.append(f"## 剔除（{len(excluded)}）")
    lines += [f"  {p}  # {reason}" for p, reason in excluded]
    return "\n".join(lines) + "\n"


def build_pack(skill_dir: Path, out_dir: Path, cfg: dict) -> Path:
    included, excluded = collect_files(skill_dir, cfg)
    zip_path = out_dir / f"{skill_dir.name}_pack_{date.today().isoformat()}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in included:
            z.write(skill_dir / rel, rel)
        z.writestr("_PACK_MANIFEST.txt", _manifest_text(skill_dir, included, excluded))
        z.writestr("解壓後上手.md", RESTORE_NOTE)
    return zip_path


def main(argv):
    if len(argv) < 2:
        print("用法: python packer.py <skill 資料夾> [輸出資料夾]")
        return 1
    skill_dir = Path(argv[1]).resolve()
    out_dir = Path(argv[2]).resolve() if len(argv) > 2 else skill_dir.parent
    cfg = pack_rules.load_exclude_config(Path(__file__).parent / "pack-exclude.json")
    zip_path = build_pack(skill_dir, out_dir, cfg)
    print(f"OK 打包完成: {zip_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3 -m pytest test_packer.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add packer.py test_packer.py
git commit -m "feat: add denylist packer producing zip + manifest + restore note"
```

---

### Task 3: Verifier part 1 — reference extraction + closure check

**Files:**
- Create: `verify_pack.py`
- Test: `test_verify_closure.py`

**Interfaces:**
- Consumes: nothing (operates on an unzipped bundle dir).
- Produces:
  - `extract_references(text: str) -> dict` → `{"imports": set, "subprocess_py": set, "assets": set, "abs_paths": set}`.
  - `closure_check(bundle_dir: Path) -> list` → list of `{"file": str, "ref": str, "kind": str, "reason": str}` violations. `kind` is one of `"escape"` (absolute path leaves the bundle) or `"missing"` (referenced file not in bundle).

- [ ] **Step 1: Write the failing test**

```python
# test_verify_closure.py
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
    # helper.py and templates/t.html exist -> not flagged
    assert not any(v["ref"] == "templates/t.html" for v in violations)


def test_closure_clean_bundle_has_no_violations(tmp_path):
    b = tmp_path / "bundle"
    b.mkdir()
    (b / "main.py").write_text("import json\nprint('ok')\n", encoding="utf-8")
    assert verify_pack.closure_check(b) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3 -m pytest test_verify_closure.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'verify_pack'`

- [ ] **Step 3: Write minimal implementation**

```python
# verify_pack.py
"""Clean-room verifier for skill packs: closure + secrets + self-test."""
import re
import sys
from pathlib import Path

_STDLIB = {
    "argparse", "json", "sys", "os", "re", "pathlib", "shutil", "subprocess",
    "importlib", "time", "datetime", "typing", "collections", "io", "csv",
    "base64", "hashlib", "urllib", "functools", "itertools", "math", "random",
    "string", "traceback", "__future__", "dataclasses", "html", "textwrap",
    "unicodedata", "glob", "tempfile", "warnings", "copy", "decimal", "enum",
    "zipfile", "fnmatch", "gc", "mimetypes",
}
_THIRD = {
    "requests", "jinja2", "openpyxl", "PIL", "win32com", "pythoncom", "bs4",
    "yaml", "dotenv", "lxml", "pytest", "urllib3", "win32process", "win32api",
}
_CODE_EXT = {".py", ".js", ".ts"}

_ABS_PATH = re.compile(r"""["']([a-zA-Z]:[\\/][^"']+|/[^"'\s]{3,})["']""")
_SUBPROC_PY = re.compile(r"""["']([\w./\\-]+\.py)["']""")
_ASSET = re.compile(r"""["']([\w./\\-]+\.(?:html|js|css|j2))["']""")
_IMPORT = re.compile(r"^\s*(?:import|from)\s+([a-zA-Z_]\w*)", re.M)


def extract_references(text: str) -> dict:
    return {
        "imports": set(_IMPORT.findall(text)),
        "subprocess_py": {Path(m).name for m in _SUBPROC_PY.findall(text)},
        "assets": {m.replace("\\", "/") for m in _ASSET.findall(text)
                   if not re.match(r"[a-zA-Z]:[\\/]", m)},
        "abs_paths": set(_ABS_PATH.findall(text)),
    }


def closure_check(bundle_dir: Path) -> list:
    py_stems = {p.stem for p in bundle_dir.rglob("*.py")}
    present = {p.relative_to(bundle_dir).as_posix() for p in bundle_dir.rglob("*") if p.is_file()}
    present_names = {p.name for p in bundle_dir.rglob("*") if p.is_file()}
    violations = []
    for f in bundle_dir.rglob("*"):
        if not f.is_file() or f.suffix not in _CODE_EXT:
            continue
        rel = f.relative_to(bundle_dir).as_posix()
        refs = extract_references(f.read_text(encoding="utf-8", errors="replace"))
        for ap in refs["abs_paths"]:
            violations.append({"file": rel, "ref": ap, "kind": "escape",
                               "reason": "絕對路徑指向包外"})
        for tgt in refs["subprocess_py"]:
            if tgt not in present_names:
                violations.append({"file": rel, "ref": tgt, "kind": "missing",
                                   "reason": "subprocess 呼叫的檔不在包內"})
        for asset in refs["assets"]:
            if asset not in present and Path(asset).name not in present_names:
                violations.append({"file": rel, "ref": asset, "kind": "missing",
                                   "reason": "引用的素材不在包內"})
        for mod in refs["imports"]:
            if mod in _STDLIB or mod in _THIRD or mod in py_stems:
                continue
            violations.append({"file": rel, "ref": mod, "kind": "missing",
                               "reason": "import 的模組不在包內（或未列入已知第三方）"})
    return violations
```

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3 -m pytest test_verify_closure.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add verify_pack.py test_verify_closure.py
git commit -m "feat: add reference extraction and closure check to verifier"
```

---

### Task 4: Verifier part 2 — secret scan, self-test, verify() + CLI

**Files:**
- Modify: `verify_pack.py` (append functions + `main`)
- Test: `test_verify_full.py`

**Interfaces:**
- Consumes: `closure_check` (Task 3).
- Produces:
  - `secret_scan(bundle_dir: Path) -> list` → `[{"file": str, "line": int, "pattern": str}]`.
  - `run_self_tests(bundle_dir: Path, python_exe) -> dict` → `{"ran": bool, "passed": bool | None, "detail": str}`.
  - `verify(zip_path: Path, python_exe=None) -> dict` → `{"closure": list, "secrets": list, "selftest": dict, "ok": bool}`. `ok` is False when closure or secrets non-empty.
  - `main(argv) -> int`.

- [ ] **Step 1: Write the failing test**

```python
# test_verify_full.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3 -m pytest test_verify_full.py -v`
Expected: FAIL with `AttributeError: module 'verify_pack' has no attribute 'secret_scan'`

- [ ] **Step 3: Write minimal implementation (append to `verify_pack.py`)**

```python
# --- append to verify_pack.py ---
import subprocess
import tempfile
import zipfile

_SECRET_PATTERNS = [
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z_\-]{30,}")),
    ("github_pat", re.compile(r"ghp_[0-9A-Za-z]{30,}")),
    ("bearer", re.compile(r"Bearer\s+[0-9A-Za-z._\-]{20,}")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----")),
    ("env_api_key", re.compile(r"[A-Z0-9_]*API_KEY\s*[=:]\s*['\"][^'\"]{16,}")),
]
_SCAN_EXT = {".py", ".js", ".ts", ".txt", ".md", ".json", ".env", ".yaml", ".yml", ".ini", ".cfg"}


def secret_scan(bundle_dir: Path) -> list:
    hits = []
    for f in bundle_dir.rglob("*"):
        if not f.is_file() or (f.suffix and f.suffix not in _SCAN_EXT):
            continue
        rel = f.relative_to(bundle_dir).as_posix()
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception:
            continue
        for i, line in enumerate(lines, 1):
            for name, pat in _SECRET_PATTERNS:
                if pat.search(line):
                    hits.append({"file": rel, "line": i, "pattern": name})
    return hits


def run_self_tests(bundle_dir: Path, python_exe) -> dict:
    if python_exe is None:
        python_exe = sys.executable
    has_setup = (bundle_dir / "check_setup.py").exists()
    has_tests = any(bundle_dir.rglob("test_*.py"))
    if not has_setup and not has_tests:
        return {"ran": False, "passed": None, "detail": "包內無 check_setup.py / test_*.py，略過"}
    cmd = [python_exe, "check_setup.py"] if has_setup else [python_exe, "-m", "pytest", "-q"]
    try:
        proc = subprocess.run(cmd, cwd=bundle_dir, capture_output=True, text=True, timeout=120)
        return {"ran": True, "passed": proc.returncode == 0,
                "detail": (proc.stdout + proc.stderr)[-2000:]}
    except Exception as e:
        return {"ran": True, "passed": False, "detail": f"執行失敗: {e}"}


def verify(zip_path: Path, python_exe=None) -> dict:
    with tempfile.TemporaryDirectory() as td:
        bundle = Path(td)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(bundle)
        closure = closure_check(bundle)
        secrets = secret_scan(bundle)
        selftest = run_self_tests(bundle, python_exe)
    ok = not closure and not secrets
    return {"closure": closure, "secrets": secrets, "selftest": selftest, "ok": ok}


def main(argv) -> int:
    if len(argv) < 2:
        print("用法: python verify_pack.py <pack.zip>")
        return 1
    result = verify(Path(argv[1]).resolve())
    print("=== 閉包檢查 ===")
    for v in result["closure"]:
        print(f"  [{v['kind']}] {v['file']} -> {v['ref']}  ({v['reason']})")
    print(f"  共 {len(result['closure'])} 個問題")
    print("=== 密鑰掃描 ===")
    for h in result["secrets"]:
        print(f"  {h['file']}:{h['line']}  ({h['pattern']})")
    print(f"  共 {len(result['secrets'])} 個命中")
    st = result["selftest"]
    print(f"=== 自帶測試 === ran={st['ran']} passed={st['passed']}")
    print(st["detail"])
    if not result["ok"]:
        print("\n❌ 驗收未通過（閉包或密鑰有問題）")
        return 1
    if st["ran"] and st["passed"] is False:
        print("\n⚠️ 靜態通過，但自帶測試失敗（可能缺帳密，請人工確認）")
    print("\n✅ 驗收通過")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3 -m pytest test_verify_full.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add verify_pack.py test_verify_full.py
git commit -m "feat: add secret scan, self-test runner, verify() and CLI"
```

---

### Task 5: Orchestrator `package.py`

**Files:**
- Create: `package.py`
- Test: `test_package.py`

**Interfaces:**
- Consumes: runs `checker.py`, `packer.py`, `verify_pack.py` as subprocesses.
- Produces:
  - `run(skill_dir: Path, python_exe=None) -> int` → 0 on success; non-zero if packer or verify fails. Checker failure is a warning, not fatal.
  - `main(argv) -> int`.

- [ ] **Step 1: Write the failing test**

```python
# test_package.py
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
    # zip produced next to the skill folder
    zips = list(tmp_path.glob("ok-skill_pack_*.zip"))
    assert len(zips) == 1


def test_run_skill_with_escape_ref_returns_nonzero(tmp_path):
    d = tmp_path / "bad-skill"
    d.mkdir()
    (d / "SKILL.md").write_text("# bad", encoding="utf-8")
    (d / "main.py").write_text("open(r'C:\\\\KE\\\\x.py')\n", encoding="utf-8")
    rc = package.run(d, python_exe=None)
    assert rc != 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `py -3 -m pytest test_package.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'package'`

- [ ] **Step 3: Write minimal implementation**

```python
# package.py
"""One-shot orchestrator: check -> pack -> verify."""
import subprocess
import sys
from pathlib import Path

import pack_rules
import packer
import verify_pack

HERE = Path(__file__).parent


def run(skill_dir: Path, python_exe=None) -> int:
    skill_dir = Path(skill_dir).resolve()
    py = python_exe or sys.executable

    # 1. 體檢（非致命，只警告）
    print("=== 體檢 (checker.py) ===")
    try:
        proc = subprocess.run([py, str(HERE / "checker.py"), str(skill_dir)],
                              capture_output=True, text=True, timeout=120)
        print(proc.stdout[-1500:])
        if proc.returncode != 0:
            print("⚠️ 體檢有必修項，建議先處理（不擋打包）")
    except Exception as e:
        print(f"⚠️ 體檢略過: {e}")

    # 2. 打包
    print("\n=== 打包 (packer.py) ===")
    cfg = pack_rules.load_exclude_config(HERE / "pack-exclude.json")
    zip_path = packer.build_pack(skill_dir, skill_dir.parent, cfg)
    print(f"OK 打包完成: {zip_path}")

    # 3. 驗收
    print("\n=== 驗收 (verify_pack.py) ===")
    result = verify_pack.verify(zip_path, python_exe)
    for v in result["closure"]:
        print(f"  [閉包/{v['kind']}] {v['file']} -> {v['ref']}")
    for h in result["secrets"]:
        print(f"  [密鑰] {h['file']}:{h['line']} ({h['pattern']})")
    if not result["ok"]:
        print("\n❌ 驗收未通過 — 這個包還不能搬")
        return 1
    print("\n✅ 全部通過 — 包可以搬了")
    return 0


def main(argv) -> int:
    if len(argv) < 2:
        print("用法: python package.py <skill 資料夾>")
        return 1
    return run(Path(argv[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `py -3 -m pytest test_package.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Run the full suite**

Run: `py -3 -m pytest -v`
Expected: PASS (all tests from Tasks 1–5)

- [ ] **Step 6: Commit**

```bash
git add package.py test_package.py
git commit -m "feat: add check->pack->verify orchestrator"
```

---

### Task 6: Docs — SKILL.md, README.md, requirements

**Files:**
- Modify: `SKILL.md`
- Modify: `README.md`
- Modify: `requirements.txt`

**Interfaces:** none (documentation only).

- [ ] **Step 1: Update `requirements.txt`**

Add a dev dependency note (append):

```
# dev/test only
pytest>=7.0
```

- [ ] **Step 2: Update `SKILL.md` — reposition and document modes**

Replace the frontmatter `description` and add a "打包模式" section. Frontmatter:

```markdown
---
name: skill-checker-packager
description: 檢查、打包並驗收 code-heavy 的 skill 專案，讓多檔（含 subprocess 腳本與素材）的 skill 能可靠搬到其他電腦。非目標：純 markdown / 單檔 skill 用不到，直接 zip 即可。
---
```

Add after the existing intro:

```markdown
## 打包模式（新增）

本工具服務對象是**用程式碼寫的 skill 作者**（多支 .py + 素材 + subprocess 編排）。
純文字 / 單檔 skill 不需要本工具，直接 zip 或放同步 repo 即可。

| 模式 | 指令 | 做什麼 |
| :--- | :--- | :--- |
| 體檢 | `python checker.py <skill>` | 可攜性靜態檢查（不變） |
| 打包 | `python packer.py <skill> [輸出夾]` | 整包搬、剔除密鑰/暫存 → zip + 清單 |
| 驗收 | `python verify_pack.py <pack.zip>` | 解壓乾淨環境 → 閉包 + 密鑰 + 自帶測試 |
| 一鍵 | `python package.py <skill>` | 體檢 → 打包 → 驗收 |

排除規則見 `pack-exclude.json`；驗收會擋下「引用逃出資料夾」與「密鑰混入包」。
```

- [ ] **Step 3: Update `README.md`**

Add a "打包與搬機" section mirroring the SKILL.md table, and note: Windows 上請用實際 python 全路徑（裸 `python` 可能是商店假捷徑）。

- [ ] **Step 4: Verify docs match reality**

Run: `py -3 checker.py .`
Expected: runs without crashing; review its output for path/doc-accuracy warnings on this repo.

- [ ] **Step 5: Commit**

```bash
git add SKILL.md README.md requirements.txt
git commit -m "docs: document packager modes and reposition for code-heavy skills"
```

---

## Self-Review

**Spec coverage:**
- §3 three modes + orchestrator → Tasks 2 (packer), 3+4 (verify), 5 (package), checker reused in 5. ✓
- §4.2 denylist → Task 1 (`pack-exclude.json` + rules). ✓
- §4.3 three gates (closure/secret/self-test) → Tasks 3, 4. ✓
- §5 outputs (zip, `_PACK_MANIFEST.txt`, `解壓後上手.md`) → Task 2. ✓
- §7 edge cases: subprocess in-bundle (T3 test), escape ref (T3+T5 test), secret renamed (T4 test), markdown-only skill (T4 self-test skip + T5 clean skill), over-exclusion missing asset (T3 missing test), no-python note (T2 restore note). ✓
- §4.5 optional two extra `checklist.json` checks: intentionally deferred (spec marks them 可選); not implemented to keep `checklist.json` untouched per Global Constraints. Noted as out-of-scope.

**Placeholder scan:** No TBD/TODO; every code step has full code. ✓

**Type consistency:** `closure_check` returns dicts with keys `file/ref/kind/reason` — used identically in Tasks 3, 4 (`verify`/`main`) and Task 5. `secret_scan` returns `file/line/pattern` — consistent in T4 and T5. `verify()` returns `closure/secrets/selftest/ok` — consumed consistently. `build_pack(skill_dir, out_dir, cfg)` signature identical in T2 and T5. ✓
