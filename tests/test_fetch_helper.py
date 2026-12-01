"""scripts/fetch_helper.py: the Remote Play program in a build, only as named and checked."""

import hashlib
import importlib.util
import io
import json
import os
import stat
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("fetch_helper", os.path.join(ROOT, "scripts", "fetch_helper.py"))
fetch_helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch_helper)


def a_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data, mode in entries:
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            z.writestr(info, data)
    return buf.getvalue()


GOOD = a_zip([("controltogether-pad-linux/controltogether-pad", b"#!/bin/sh\n", 0o100755),
              ("controltogether-pad-linux/lib/libchiaki.so", b"lib", 0o100644)])


def release(data, tag="v1.0.0"):
    return {"repo": "Crypto90/ControlTogether", "tag": tag,
            "assets": {"linux": {"name": "controltogether-pad-linux.zip", "sha256": hashlib.sha256(data).hexdigest()}}}


def test_the_bundled_release_file_is_well_formed():
    with open(os.path.join(ROOT, "cryptopad", "helper", "release.json"), encoding="utf-8") as f:
        r = json.load(f)
    assert r["repo"] == "Crypto90/ControlTogether"
    assert set(r["assets"]) == {"windows", "macos", "linux"}
    if r["tag"]:  # once named, every system's zip has its sum
        assert all(len(a["sha256"]) == 64 for a in r["assets"].values())


def test_a_named_and_checked_program(tmp_path):
    asked = []
    exe = fetch_helper.fetch(release(GOOD), "linux", str(tmp_path), False, get=lambda url: asked.append(url) or GOOD)
    assert asked == ["https://github.com/Crypto90/ControlTogether/releases/download/v1.0.0/controltogether-pad-linux.zip"]
    assert exe.endswith(os.path.join("linux", "controltogether-pad-linux", "controltogether-pad"))
    if sys.platform != "win32":
        assert os.stat(exe).st_mode & stat.S_IXUSR
    assert (tmp_path / "linux" / "controltogether-pad-linux" / "lib" / "libchiaki.so").read_bytes() == b"lib"


def test_nothing_named(tmp_path, capsys):
    assert fetch_helper.fetch(release(GOOD, tag=""), "linux", str(tmp_path), False, get=None) == ""
    assert "no Remote Play" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        fetch_helper.fetch(release(GOOD, tag=""), "linux", str(tmp_path), True, get=None)


def test_a_wrong_or_missing_sum_is_refused(tmp_path):
    r = release(GOOD)
    with pytest.raises(SystemExit) as e:
        fetch_helper.fetch(r, "linux", str(tmp_path), False, get=lambda url: GOOD + b"x")
    assert "refused" in str(e.value)
    r["assets"]["linux"]["sha256"] = ""
    with pytest.raises(SystemExit):
        fetch_helper.fetch(r, "linux", str(tmp_path), False, get=lambda url: GOOD)
    assert not (tmp_path / "linux").exists()


@pytest.mark.parametrize("name", ["../evil", "/etc/evil", "a/../../evil", "C:/evil"])
def test_entries_outside_the_folder_are_refused(tmp_path, name):
    data = a_zip([(name, b"x", 0o100644)])
    with pytest.raises(SystemExit):
        fetch_helper.fetch(release(data), "linux", str(tmp_path / "in"), False, get=lambda url: data)
    assert not (tmp_path / "evil").exists()


def test_links_and_a_zip_without_the_program_are_refused(tmp_path):
    data = a_zip([("controltogether-pad", b"/bin/sh", 0o120777)])
    with pytest.raises(SystemExit):
        fetch_helper.fetch(release(data), "linux", str(tmp_path), False, get=lambda url: data)
    data = a_zip([("readme.txt", b"hi", 0o100644)])
    with pytest.raises(SystemExit) as e:
        fetch_helper.fetch(release(data), "linux", str(tmp_path), False, get=lambda url: data)
    assert "holds no" in str(e.value)
