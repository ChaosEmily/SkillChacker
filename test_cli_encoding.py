"""Regression: CLI entry points must not crash printing emoji on a
non-UTF-8 console (e.g. Windows cp950). They reconfigure stdout/stderr to
UTF-8 before any print. See the packager smoke test that surfaced this."""
import io
import sys

import packer
import verify_pack
import package


def _cp950_streams(monkeypatch):
    out = io.TextIOWrapper(io.BytesIO(), encoding="cp950")
    err = io.TextIOWrapper(io.BytesIO(), encoding="cp950")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)


def test_packer_main_reconfigures_stdout(monkeypatch):
    _cp950_streams(monkeypatch)
    packer.main(["packer.py"])          # usage path; reconfigure runs first
    assert sys.stdout.encoding.lower() == "utf-8"


def test_verify_main_reconfigures_stdout(monkeypatch):
    _cp950_streams(monkeypatch)
    verify_pack.main(["verify_pack.py"])
    assert sys.stdout.encoding.lower() == "utf-8"


def test_package_main_reconfigures_stdout(monkeypatch):
    _cp950_streams(monkeypatch)
    package.main(["package.py"])
    assert sys.stdout.encoding.lower() == "utf-8"
