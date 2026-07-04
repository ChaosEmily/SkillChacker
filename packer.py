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
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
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
