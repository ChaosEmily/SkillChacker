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

_ABS_PATH = re.compile(r"""r?["']([a-zA-Z]:[\\/][^"']+|/[^"'\s]{3,})["']""")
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
        for mod in refs["imports"]:
            if mod in _STDLIB or mod in _THIRD or mod in py_stems:
                continue
            violations.append({"file": rel, "ref": mod, "kind": "missing",
                               "reason": "import 的模組不在包內（或未列入已知第三方）"})
    return violations
