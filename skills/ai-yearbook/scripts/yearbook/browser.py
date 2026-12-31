"""Render with an installed Chromium browser, using a disposable profile and local HTML."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile


def locate():
    if sys.platform == "darwin":
        for base in (Path("/Applications"), Path.home() / "Applications"):
            for name in ("Google Chrome", "Microsoft Edge", "Chromium"):
                exe = base / (name + ".app") / "Contents/MacOS" / name
                if exe.is_file() and os.access(exe, os.X_OK):
                    return exe
    elif os.name == "nt":
        for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if not os.environ.get(key):
                continue
            for name in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
                exe = Path(os.environ[key]) / name
                if exe.is_file():
                    return exe
    else:
        for name in ("chromium", "google-chrome", "google-chrome-stable", "chromium-browser", "microsoft-edge"):
            path = shutil.which(name)
            if path:
                return Path(path)
    return None


# Only the temporary render copy has this script. The delivered HTML remains scrollable.
SELECT = """
<script>
const pages = [...document.querySelectorAll('main .frame')];
const index = Number(location.hash.slice(1));
const frame = pages[index];
if (pages.length === 9 && frame && frame.querySelectorAll('.plot text').length) {
  document.querySelector('main').replaceChildren(frame);
  resize();
  document.body.dataset.rendered = index + '-' + frame.querySelector('.poster').dataset.kind;
}
</script>
"""


def render(out, exe):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        page = root / "print.html"
        source = (out / "index.html").read_text(encoding="utf8")
        page.write_text(source.replace("</body>", SELECT + "</body>"), encoding="utf8")
        images = root / "高清图"
        images.mkdir()
        flags = [exe, "--headless", "--disable-gpu", "--hide-scrollbars",
                 "--window-size=540,720", "--force-device-scale-factor=2",
                 "--no-first-run", "--no-default-browser-check", "--disable-default-apps",
                 "--disable-background-networking", "--disable-sync", "--disable-breakpad",
                 "--disable-extensions", "--disable-component-update", "--use-mock-keychain",
                 "--password-store=basic", "--host-resolver-rules=MAP * ~NOTFOUND",
                 "--user-data-dir=" + str(root / "profile"), "--dump-dom"]
        with ZipFile(root / "九宫格.zip", "x") as archive:
            for i in range(9):
                png = root / "capture.png"
                proc = subprocess.run([*flags, "--screenshot=" + str(png), page.as_uri() + f"#{i}"],
                                      cwd=root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      stdin=subprocess.DEVNULL, timeout=40, check=True)
                match = re.search(rb'<body data-rendered="' + str(i).encode() + rb'-([a-z-]+)"', proc.stdout)
                if not match or not png.is_file():
                    raise RuntimeError("浏览器未完成渲染")
                name = f"{i+1:02}-" + match[1].decode() + ".png"
                png.rename(images / name)
                archive.write(images / name, name)
        shutil.copytree(images, out / "高清图")
        shutil.copyfile(root / "九宫格.zip", out / "九宫格.zip")
