"""Generated output for the test project's headers must match tests/golden (UPDATE_GOLDEN=1 refreshes it)."""

import os

import pytest

from gdautobind.__main__ import generate

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "test_project", "src")
GOLDEN = os.path.join(HERE, "golden")
HEADERS = ["player.h", "kitchen_sink.h", "stats/hit_component.h", "hit_reactor.h"]


@pytest.mark.parametrize("header", HEADERS)
def test_golden(header, tmp_path):
    generate(os.path.join(SRC, header), SRC, str(tmp_path))
    stem = os.path.splitext(os.path.basename(header))[0]
    for suffix in (".gen.h", ".gen.cpp"):
        produced = (tmp_path / (stem + suffix)).read_text()
        golden_path = os.path.join(GOLDEN, stem + suffix)
        if os.environ.get("UPDATE_GOLDEN"):
            with open(golden_path, "w", newline="\n") as f:
                f.write(produced)
        with open(golden_path) as f:
            assert produced == f.read(), f"{stem + suffix} differs from golden; rerun with UPDATE_GOLDEN=1 if intended"


def test_regeneration_is_a_no_op(tmp_path):
    header = os.path.join(SRC, "player.h")
    assert generate(header, SRC, str(tmp_path))
    before = {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()}
    assert generate(header, SRC, str(tmp_path)) == []
    assert {p.name: p.stat().st_mtime_ns for p in tmp_path.iterdir()} == before
