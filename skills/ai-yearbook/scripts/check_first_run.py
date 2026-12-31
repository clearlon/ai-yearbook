"""Offline smoke test in an empty user home. All inputs are invented and temporary."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def check(root, png):
    home = root / "测试 账户"
    home.mkdir()
    skill = root / "本地技能" / "ai-yearbook"
    src = Path(__file__).resolve().parent.parent
    for folder in ("scripts", "assets"):
        shutil.copytree(src / folder, skill / folder, ignore=shutil.ignore_patterns("__pycache__"))
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "LANG", "LC_ALL",
        "PROGRAMFILES", "PROGRAMFILES(X86)", "PLAYWRIGHT_BROWSERS_PATH"}}
    for k in ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR", "APPDATA", "LOCALAPPDATA", "XDG_CACHE_HOME"):
        env[k] = str(home)

    def run(*flags, success=True):
        r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(skill / "scripts/run.py"),
                            "--offline", *flags], cwd=root, env=env, capture_output=True, timeout=180)
        if (r.returncode == 0) != success:
            raise RuntimeError("首次使用自检失败", flags, r.returncode)
        return (r.stdout + r.stderr).decode("utf8")

    run("--check")
    run(success=False)
    downloads = home / "Downloads"
    assert not downloads.exists()
    path = home / ".codex/sessions/rollout-example.jsonl"
    path.parent.mkdir(parents=True)
    marker = "合成内容_ONLY_NOT_FOR_DISPLAY"
    year = datetime.now(timezone(timedelta(hours=8))).year
    rows = [dict(type="session_meta", payload=dict(id="sample")),
            dict(type="response_item", timestamp=f"{year}-01-01T10:00:00+08:00",
                 payload=dict(type="message", role="user", id="1",
                              content=[dict(type="input_text", text=marker)]))]
    original = "\n".join(map(json.dumps, rows)).encode()
    path.write_bytes(original)
    run(*([] if png else ["--html-only"]))
    folder = next(downloads.iterdir())
    audit = json.loads((folder / "coverage.json").read_bytes())
    assert audit["mode"] == "local" and audit["messages"] == audit["activeDays"] == 1
    assert audit["sources"]["codex"]["messages"] == 1
    for name in ("index.html", "coverage.json"):
        text = (folder / name).read_text(encoding="utf8")
        assert marker not in text and str(home) not in text
    if png:
        with ZipFile(folder / "九宫格.zip") as z:
            assert len(set(z.namelist())) == 9 and not z.testzip()
    run("--html-only")
    assert len(list(downloads.glob("*/index.html"))) == 2 and path.read_bytes() == original
    (skill / "assets/icons.svg").unlink()
    assert "icons.svg" in run("--check", success=False)
    print("首次使用自检通过。空账户、单条记录、重复运行、原件保护、缺少图标" + ("、九张 PNG" if png else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--png", action="store_true", help="还需本机可用的图片渲染环境")
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp).resolve(), parser.parse_args().png)
