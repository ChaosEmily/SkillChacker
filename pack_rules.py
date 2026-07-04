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

        # Handle ** patterns (fnmatch doesn't understand **)
        if g.startswith("**/"):
            # Pattern like **/*.log - match the subpattern against any component
            subpattern = g[3:]  # Remove **/
            if fnmatch(rel_path, subpattern) or fnmatch(name, subpattern):
                return True

        if g.endswith("/**"):
            # Pattern like **/__pycache__/** - check if directory appears in path
            prefix = g[:-3]  # Remove /**
            if prefix.startswith("**/"):
                prefix = prefix[3:]  # Remove **/
            # Check if this directory name appears in any component of the path
            for component in rel_path.split("/"):
                if fnmatch(component, prefix):
                    return True
    return False


def should_exclude(rel_path: str, cfg: dict) -> bool:
    if _matches_any(rel_path, cfg["keep_globs"]):
        return False
    return _matches_any(rel_path, cfg["exclude_globs"])
