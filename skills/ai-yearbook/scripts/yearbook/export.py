"""Offline HTML, poster and Live Photo rendering. No library imports or network calls."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
DASH = HERE.parents[1] / "assets"


def read(path):
    return path.read_text(encoding="utf-8")


def inline(obj):
    return json.dumps(obj, ensure_ascii=False).replace("<", r"\u003c")


def html(report):
    meta = json.loads(read(DASH / "agents.json"))
    fields = dict(css=read(DASH / "theme.css") + read(HERE / "style.css"),
                  icons=read(DASH / "icons.svg"), brand=read(DASH / "brand.html"),
                  script=read(HERE / "cards.js"), report=inline(report), meta=inline(meta))
    return re.sub(r"@@(\w+)@@", lambda m: fields[m[1]], read(HERE / "page.html"))


def tool(args):
    subprocess.run(args, check=True, timeout=180)


def movie(page, index, target):
    page.evaluate(read(HERE / "motion.js"), index)
    cmd = ["ffmpeg", "-loglevel", "error", "-framerate", "30", "-f", "image2pipe",
           "-vcodec", "png", "-i", "pipe:0", "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
           "-c:v", "libx264", "-bf", "0", "-g", "30", "-crf", "13", "-preset", "veryfast",
           "-colorspace", "bt709", "-color_trc", "bt709", "-color_primaries", "bt709", str(target)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for frame in range(90):
            page.evaluate("i=>window.paint(i)", frame)
            proc.stdin.write(page.screenshot())
        proc.stdin.close()
        if proc.wait(timeout=60):
            raise RuntimeError("FFmpeg 编码失败")


def posters(out, live):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("请安装 playwright 和 Chromium，离线 HTML 已生成。") from None
    images = out / "高清图"
    images.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 540, "height": 720}, device_scale_factor=2, offline=True)
        errors = []
        page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
        page.goto((out / "index.html").as_uri())
        page.evaluate("document.fonts.ready")
        cards = page.locator(".poster")
        if cards.count() != 9 or errors:
            raise RuntimeError("年报卡片渲染不完整")
        with ZipFile(out / "九宫格.zip", "x") as archive:
            for i, card in enumerate(cards.all(), 1):
                name = f"{i:02}-{card.get_attribute('data-kind')}.png"
                card.screenshot(path=images / name)
                archive.write(images / name, name)
        if live:
            live_photos(page, out, sorted(images.glob("*.png")))
        browser.close()


def live_photos(page, out, images):
    if sys.platform != "darwin" or not all(shutil.which(k) for k in ("ffmpeg", "xcrun")):
        raise RuntimeError("实况导出需 macOS、Xcode 命令行工具和 FFmpeg。静态九宫格已生成。")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("Pair", "Verify"):
            tool(["xcrun", "swiftc", "-suppress-warnings", str(HERE / f"{name}.swift"),
                  "-o", str(folder / name)])
        pairs = folder / "Live"
        pairs.mkdir()
        names = []
        for i, image in enumerate(images):
            print(f"Live Photo {i+1}/9", flush=True)
            page.reload()
            clip = folder / f"{i}.mp4"
            movie(page, i, clip)
            names.append(str(pairs / image.stem))
            tool([str(folder / "Pair"), str(image), str(clip), names[-1]])
        tool([str(folder / "Verify"), *names])
        shutil.copytree(pairs, out / "Live")
