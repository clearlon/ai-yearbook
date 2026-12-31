"""Offline renderer. Accept a prepared aggregate on stdin, never a conversation shard."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

from . import browser, export


def render(out, mode, report):
    (out / "index.html").write_text(export.html(report), encoding="utf8")
    if mode == "html":
        return
    if mode == "browser":
        browser.render(out, os.environ["YEARBOOK_BROWSER"])
    else:
        export.posters(out, mode == "live")
    with ZipFile(out / "九宫格.zip") as z:
        names = sorted(z.namelist())
        if len(names) != 9 or z.testzip():
            raise RuntimeError("PNG archive")
        fingerprints = set()
        for i, name in enumerate(names, 1):
            png = z.read(name)
            fingerprints.add(hashlib.sha256(png).digest())
            if (not png.startswith(b"\x89PNG\r\n\x1a\n") or len(png) < 20000
                    or not name.startswith(f"{i:02}-") or png != (out / "高清图" / name).read_bytes()
                    or struct.unpack(">II", png[16:24]) != (1080, 1440)):
                raise RuntimeError("PNG dimensions")
        if len(fingerprints) != 9:
            raise RuntimeError("重复的截图")
    print("PNG 9/9 · 1080 × 1440 · ZIP OK")


if __name__ == "__main__":
    render(Path(sys.argv[1]), sys.argv[2], json.loads(sys.stdin.buffer.read()))
