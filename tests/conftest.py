import json
import struct
import zlib
from pathlib import Path

import pytest

from explainer_dsl import pages, video  # noqa: F401
from explainer_dsl.checker import check
from explainer_dsl.diagnostics import BeatError

BASE = '''deck "Fixture" {
  use shot = file("shot.png")
  use m = metrics("metrics.json")
  hook "Typed explainers *work*" { say "This deck passed the typechecker." }
  proof shot "Real compiler *output*" { say "This capture is real compiler output." }
  callout "Tests *passing*" { stat m.tests.passed; say "Every test in the suite passes." }
  stamp "Done" { item "Parsed" DONE; item "Checked" DONE; item "Rendered" LIVE; say "Parsed, checked and rendered." }
}
'''
METRICS = {
    "tests": {"passed": 12, "total": 12},
    "css": {"before": {"value": 29.3, "unit": "KB"}, "after": {"value": 25.5, "unit": "KB"}},
    "latency": {"value": 120, "unit": "ms"},
    "name": "not a number",
}


def png(path: Path, shade: int = 200, size: int = 96):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\x00" + bytes([shade, shade, shade]) * size for _ in range(size))
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


@pytest.fixture
def base(tmp_path):
    png(tmp_path / "shot.png")
    (tmp_path / "metrics.json").write_text(json.dumps(METRICS))
    return tmp_path


@pytest.fixture
def accepts(base):
    def run(source):
        return check(source, base)[0]
    return run


@pytest.fixture
def rejects(base):
    def run(source, code, line=None):
        with pytest.raises(BeatError) as caught:
            check(source, base)
        found = [d for d in caught.value.diagnostics if d.code == code]
        assert found, f"expected {code}, got {caught.value.codes}"
        if line is not None:
            assert found[0].span.line == line
        return found[0]
    return run


def edit(old, new, source=BASE):
    assert old in source
    return source.replace(old, new)
