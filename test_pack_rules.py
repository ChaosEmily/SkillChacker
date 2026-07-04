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
