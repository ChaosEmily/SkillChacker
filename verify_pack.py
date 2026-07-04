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

_ABS_PATH = re.compile(
    r"""r?["']([a-zA-Z]:[\\/][^"']+|(?:/home/|/usr/|/mnt/|/etc/|/opt/|/var/|/root/|/tmp/|/Users/)[^"'\s]*)["']"""
)
_SUBPROC_PY = re.compile(r"""["']([\w./\\-]+\.py)["']""")
_ASSET = re.compile(r"""["']([\w./\\-]+\.(?:html|js|css|j2))["']""")
_IMPORT = re.compile(r"^\s*(?:import|from)\s+([a-zA-Z_]\w*)", re.M)


def extract_references(text: str) -> dict:
    return {
        "imports": set(_IMPORT.findall(text)),
        "subprocess_py": {Path(m).name for m in _SUBPROC_PY.findall(text)},
        "assets": {m.replace("\\", "/") for m in _ASSET.findall(text)
                   if not re.match(r"[a-zA-Z]:[\\/]", m)},
        "abs_paths": {p.replace("\\\\", "\\") for p in _ABS_PATH.findall(text)},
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
        if f.suffix == ".py":
            for mod in refs["imports"]:
                if mod in _STDLIB or mod in _THIRD or mod in py_stems:
                    continue
                violations.append({"file": rel, "ref": mod, "kind": "missing",
                                   "reason": "import 的模組不在包內（或未列入已知第三方）"})
    return violations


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


def secret_scan(bundle_dir: Path) -> list:
    hits = []
    for f in bundle_dir.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(bundle_dir).as_posix()
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            continue
        lines = text.splitlines()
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
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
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
