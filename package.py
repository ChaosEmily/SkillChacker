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
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if len(argv) < 2:
        print("用法: python package.py <skill 資料夾>")
        return 1
    return run(Path(argv[1]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
