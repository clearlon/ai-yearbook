"""One-shot local AI yearbook. Isolate collection from the HTML/media renderer."""
import argparse
from collections import Counter
from datetime import date, datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.dont_write_bytecode = True
if sys.version_info < (3, 9):
    raise SystemExit("需要 Python 3.9 或更新版本，请让 Agent 选择其他可用解释器。")


def check_files():
    assets = ("agents.json", "brand.html", "icons.svg", "rates.json", "theme.css")
    pages = ("__init__.py", "__main__.py", "browser.py", "model.py", "export.py", "cards.js",
             "page.html", "style.css", "Pair.swift", "Verify.swift", "motion.js")
    modules = ("__init__", "adapters", "collect", "doubao", "yuanbao", "frustration", "inventory",
               "optional", "privacy", "semantic", "sources", "stats", "usage")
    required = [BASE.parent / "assets" / f for f in assets]
    required.extend(BASE / "yearbook" / f for f in pages)
    required.extend(BASE / "agent_observatory" / (m + ".py") for m in modules)
    required.extend(BASE / f for f in ("demo.py", "doubao_export.py", "doubao_desktop.py",
                                        "doubao_read.js", "doubao_wire.py", "check_doubao.py", "yuanbao_web.py", "check_yuanbao.py"))
    missing = [p.name for p in required if not p.is_file() or not p.stat().st_size]
    if missing:
        raise SystemExit("技能文件不完整，请解压整个 ai-yearbook 目录。缺少 " + "、".join(missing))


check_files()
from agent_observatory import inventory, optional, doubao
from agent_observatory.usage import BEIJING
from yearbook import browser, model


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="只检查技能与本机环境，不读会话、不下载")
    mode.add_argument("--demo", action="store_true", help="仅用临时合成源完整试跑")
    mode.add_argument("--local", action="store_true", help="只读统计本人支持的本机入口（默认）")
    mode.add_argument("--data", type=Path, help="只读本人观测站 data 目录，跳过原生采集")
    mode.add_argument("--doubao-only", action="store_true", help="仅用本人豆包消息表做年报")
    mode.add_argument("--yuanbao-only", action="store_true", help="只统计腾讯元宝")
    mode.add_argument("--check-yuanbao", action="store_true", help="临时登录元宝，最多检查侧栏前 5 个会话，仅输出数量")
    yb = p.add_mutually_exclusive_group()
    yb.add_argument("--yuanbao", type=Path, help="指定元宝 JSON、ZIP 或专用目录")
    yb.add_argument("--export-yuanbao", action="store_true", help="本人登录独立元宝窗口后读取侧栏可见会话")
    db = p.add_mutually_exclusive_group()
    db.add_argument("--doubao-csv", type=Path, help="本次使用已有豆包 messages.csv，不覆盖默认表")
    db.add_argument("--export-doubao", action="store_true", help="先从 Mac 豆包客户端导出全量可见会话")
    p.add_argument("--restart-doubao", action="store_true", help="本人已同意临时重启豆包")
    p.add_argument("--supplement", type=Path, metavar="DATA",
                   help="搭配 --local，仅从本人分片补充其他产品")
    p.add_argument("--year", type=int, default=datetime.now(BEIJING).year)
    p.add_argument("--output", type=Path, help="全新输出目录")
    media = p.add_mutually_exclusive_group()
    media.add_argument("--html-only", action="store_true")
    media.add_argument("--live", action="store_true", help="同时生成实况照片（macOS）")
    p.add_argument("--offline", action="store_true", help="不自动下载缺失的渲染依赖")
    p.add_argument("--wechat", type=Path, metavar="SNAPSHOT")
    p.add_argument("--review", type=Path, metavar="SNAPSHOT")
    p.add_argument("--quote", action="store_true", help="核验同一批分片的已复核短语")
    p.add_argument("--costs", type=Path, metavar="LEDGER")
    p.add_argument("--motto", default="那些和 AI 聊过的日子，拼成了这一年。")
    p.add_argument("--compare-note", default="")
    p.add_argument("--history-note", default="")
    args = p.parse_args()
    if not (args.check or args.demo or args.data or args.doubao_only or args.yuanbao_only or args.check_yuanbao):
        args.local = True
    if (args.yuanbao or args.export_yuanbao) and not (args.local or args.yuanbao_only):
        p.error("元宝来源只能搭配 --local 或 --yuanbao-only。")
    if args.offline and (args.check_yuanbao or args.export_yuanbao):
        p.error("离线模式不启动元宝网页。")
    if args.yuanbao:
        args.yuanbao = args.yuanbao.expanduser().absolute()
    if (args.doubao_csv or args.export_doubao) and not (args.local or args.doubao_only):
        p.error("指定豆包来源只能搭配 --local 或 --doubao-only。")
    if args.restart_doubao and not args.export_doubao:
        p.error("--restart-doubao 只能搭配 --export-doubao。")
    if args.export_doubao and args.offline:
        p.error("离线模式不调用豆包桌面端。")
    if args.demo and (args.wechat or args.review or args.costs or args.quote):
        p.error("演示模式只接受内置的合成数据。")
    if args.quote and not (args.data and args.review):
        p.error("--quote 需要 --data 和 --review，用于核对原始证据。")
    if not 2000 <= args.year <= 2100 or not args.demo and args.year > datetime.now(BEIJING).year:
        p.error("请检查统计年份。")
    if args.supplement and not args.local:
        p.error("--supplement 仅搭配 --local 使用。")
    for option in ("data", "supplement"):
        supplied = getattr(args, option)
        if not supplied:
            continue
        path = supplied.expanduser().absolute()
        setattr(args, option, path)
        if path.resolve() != path or not (path / "machines").is_dir():
            p.error("请提供自己的 data 目录，需包含 machines 子目录且不能经过链接。")
    return args


def output_path(a):
    if a.output:
        path = a.output.expanduser()
        if path.is_symlink():
            raise ValueError("请选择仓库、技能和数据目录以外的新目录。")
        out = path.resolve()
    else:
        base = Path.home() / "Downloads" / f"AI年报-{a.year}-{'演示' if a.demo else '个人'}"
        out = base
        i = 1
        while out.exists():
            i += 1
            out = base.with_name(f"{base.name}-{i}")
        out = out.resolve()
    if (out.exists() or out.is_relative_to(BASE.parent) or any(p and out.is_relative_to(p) for p in (a.data, a.supplement))
            or any((p / ".git").exists() for p in out.parents)):
        raise ValueError("请选择仓库、技能和数据目录以外的新目录。")
    return out


def prepare(a, scratch):
    home = scratch / "demo" if a.demo else Path.home().resolve()
    year = a.year
    expected = None
    if a.demo:
        import demo
        expected = demo.fixtures(home, year)
    rows, status = inventory.prepare(home, a.data, a.supplement, doubao_csv=a.doubao_csv,
                                     only_doubao=a.doubao_only, yuanbao_path=a.yuanbao,
                                     only_yuanbao=a.yuanbao_only, yuanbao_web=a.yuanbao_web)
    counts = Counter()
    end = date(year, 12, 31)
    if not a.demo:
        end = min(end, datetime.now(BEIJING).date())
    try:
        report = model.aggregate(rows, year, end, counts)
    finally:
        inventory.summarize(status, counts)
        if not sum(counts.values()):
            if any(x.get("decoded") for x in status.values()):
                print("识别到记录，但指定年份没有符合条件的本人发言。请核对年份和时间信息。")
            else:
                print("没有识别到可用记录。请核对本机账户、文件权限，或提供自己的豆包表、元宝导出或观测站分片。")
            print("没有生成个人报告。只想预览可单独使用 --demo。")
        for name, entry in status.items():
            print(name, entry["status"], entry["messages"], ",".join(entry["issues"]))
    if a.demo:
        demo.review_fixture(home, rows, year)
        a.review, a.wechat, a.costs = home / "review.json", home / "snapshot.json", home / "ledger.json"
    evidence = home / "evidence.json" if a.demo else (a.data / "reviews/frustration.json" if a.quote else None)
    topics = {}
    for key, path, load in (
        ("comparison", a.wechat, lambda p: model.comparison(optional.local_wechat(p), year)),
        ("fees", a.costs, lambda p: optional.expenses(p, year)),
        ("review", a.review, lambda p: model.reviewed(optional.reviewed_snapshot(p, rows, evidence),
                                                     year, bool(evidence))),
    ):
        if not path:
            topics[key] = "disabled"
            continue
        try:
            value = load(path.expanduser().absolute())
        except (ValueError, KeyError, IndexError, AttributeError, TypeError, OSError, OverflowError):
            value = None
        if value:
            report[key] = value
            topics[key] = "ok"
        else:
            topics[key] = "unavailable"
            print(key, "unavailable，使用替代页")
    if a.quote and not report.get("review", {}).get("phrase"):
        print("没有可验证的重复短语，已省略。")
    if expected:
        if (counts != expected[0] or sum(bool(x) for x in report["days"]) != expected[1]
                or report["fees"]["cash"] != expected[2] or report["review"]["phrase"] != demo.PHRASE
                or report["comparison"]["ai"] != [sum(m.values()) for m in report["months"]]):
            raise RuntimeError("演示数据核对失败")
        print("合成原始记录、逐月条数、活跃天数、复核短语、账本核对通过。")
    report.update(demo=a.demo, motto=a.motto, compareNote=a.compare_note, historyNote=a.history_note)
    mode = "demo" if a.demo else "data" if a.data else "yuanbao" if a.yuanbao_only else "doubao" if a.doubao_only else "local"
    audit = dict(mode=mode, through=report["through"],
                 messages=sum(report["days"]), activeDays=sum(bool(v) for v in report["days"]),
                 sources=status, topics=topics)
    return report, audit


def clean_env(scratch):
    keep = {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC", "LANG", "LC_ALL",
            "PLAYWRIGHT_BROWSERS_PATH", "DEVELOPER_DIR"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    for key in ("HOME", "USERPROFILE", "TMP", "TEMP", "TMPDIR", "XDG_CACHE_HOME", "APPDATA", "LOCALAPPDATA"):
        env[key] = str(scratch)
    env["SWIFT_MODULECACHE_PATH"] = str(scratch / "modules")
    env["CLANG_MODULE_CACHE_PATH"] = str(scratch / "clang")
    return env


def runtime(a, env, use_browser=True, web=False):
    """Use an already available browser first. Install into an isolated cache only if needed."""
    if a.html_only and not web:
        return sys.executable, "html"
    mode = "live" if a.live else "png"
    if a.live and (sys.platform != "darwin" or not all(shutil.which(x) for x in ("xcrun", "ffmpeg"))):
        print("缺少 macOS、Xcode 命令行工具或 FFmpeg，保留静态图片。")
        mode = "png"
    cache = Path.home() / ".cache/ai-yearbook" / f"pw-1.58-{sys.version_info.major}.{sys.version_info.minor}"
    exe = cache / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    check = ("from playwright.sync_api import sync_playwright\n"
             "with sync_playwright() as p:\n b=p.chromium.launch(); b.close()")
    if web:
        check = ("from pathlib import Path\nfrom playwright.sync_api import sync_playwright\n"
                 "with sync_playwright() as p:\n raise SystemExit(not Path(p.chromium.executable_path).is_file())")
    def usable(python):
        try:
            return subprocess.run([str(python), "-I", "-B", "-c", check], cwd=BASE,
                                  env=env, capture_output=True, timeout=60).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False
    if not env.get("PLAYWRIGHT_BROWSERS_PATH"):
        if sys.platform == "darwin":
            browsers = Path.home() / "Library/Caches/ms-playwright"
        elif os.name == "nt":
            browsers = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local")) / "ms-playwright"
        else:
            browsers = Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache")) / "ms-playwright"
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    if usable(sys.executable):
        return sys.executable, mode
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(cache / "browsers")
    if exe.is_file() and usable(exe):
        return exe, mode
    system_browser = browser.locate() if use_browser and not web else None
    if mode == "png" and system_browser:
        env["YEARBOOK_BROWSER"] = str(system_browser)
        return sys.executable, "browser"
    if not a.offline:
        print("首次准备渲染环境，仅下载 Playwright 与 Chromium。", flush=True)
        try:
            for cmd in ([sys.executable, "-I", "-m", "venv", str(cache)],
                        [str(exe), "-I", "-m", "pip", "install", "--disable-pip-version-check",
                         "--only-binary=:all:", "playwright==1.58.0"],
                        [str(exe), "-I", "-m", "playwright", "install", "chromium", *([] if web else ["--only-shell"])]):
                subprocess.run(cmd, env=env, cwd=BASE, check=True, timeout=420)
            if usable(exe):
                return exe, mode
        except (OSError, subprocess.SubprocessError):
            pass
    if web:
        raise SystemExit("元宝网页模式需要 Playwright 与完整 Chromium。也可用 --yuanbao 指定已有导出。")
    if system_browser:
        env["YEARBOOK_BROWSER"] = str(system_browser)
        return sys.executable, "browser"
    print("缺少可用的图片渲染环境，保留离线 HTML。请检查 Chrome、Edge 或 Playwright 与 Chromium。")
    return sys.executable, "html"


def web_history(a):
    # The helper has a disposable home. Only projected user rows travel through a private pipe.
    with tempfile.TemporaryDirectory(prefix="yearbook-yuanbao-") as tmp:
        env = clean_env(Path(tmp).resolve())
        python, _ = runtime(a, env, web=True)
        if sys.platform.startswith("linux"):
            for key in ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR"):
                if key in os.environ:
                    env[key] = os.environ[key]
        print("请在独立的腾讯元宝窗口内登录并展开历史侧栏，等待上限 3 分钟。", flush=True)
        helper = ("import sys,json;sys.path.insert(0,sys.argv[1]);from yuanbao_web import send_result;"
                  "send_result()")
        result = subprocess.run([str(python), "-I", "-B", "-X", "utf8", "-c", helper, str(BASE),
                                 "test" if a.check_yuanbao else "read"], env=env, cwd=BASE,
                                stdin=subprocess.DEVNULL, capture_output=True)
        if result.returncode:
            reasons = {
                10: "未找到历史列表，请确认已登录并展开侧栏。",
                11: "历史列表过长，未确认已到末尾。",
                12: "没有带时间的本人文字。",
                13: "未能打开会话，请确认登录仍有效。",
                14: "会话缺页或部分消息格式无法识别。",
                15: "会话编号与侧栏不一致。",
                16: "暂不支持当前网页的会话格式。",
            }
            reason = reasons.get(result.returncode, "请检查浏览器、登录、网络或网页格式。")
            raise SystemExit("元宝读取未完成。" + reason + "未生成年报。")
        rows, info = json.loads(result.stdout)
        print("元宝侧栏会话", info["files"], "可识别本人文字", info["prompts"], "异常项", info["read_errors"])
        return rows, info


def main():
    os.umask(0o077)
    a = arguments()
    if a.check:
        for script in BASE.rglob("*.py"):
            if script.resolve() == script:
                try:
                    compile(script.read_bytes(), str(script), "exec")
                except SyntaxError:
                    raise SystemExit("技能脚本不兼容或损坏，请检查 " + script.name) from None
        print("技能文件齐全，Python", sys.version.split()[0], sys.platform)
        print("系统浏览器", "已找到" if browser.locate() else "未找到，生成时检查 Playwright")
        print("Codex 压缩记录支持", "zstd 已找到" if shutil.which("zstd") else "未找到 zstd，普通记录可用")
        print("豆包桌面客户端", "已找到，未检查登录态" if sys.platform == "darwin" and
              Path("/Applications/Doubao.app/Contents/MacOS/Doubao").is_file() else "未找到，可用已有导出表")
        print("实况工具", "已找到，导出时验证" if sys.platform == "darwin" and
              all(shutil.which(k) for k in ("xcrun", "ffmpeg")) else "不齐全或非 macOS")
        return
    if a.check_yuanbao:
        web_history(a)
        return
    out = output_path(a)
    a.yuanbao_web = web_history(a) if a.export_yuanbao else None
    if a.export_doubao:
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(BASE / "doubao_export.py"), "--desktop"]
        if a.restart_doubao:
            cmd.append("--restart")
        # The export subprocess owns client startup and shutdown. Only use its verified result.
        directory = Path.home() / ".local/share/ai-yearbook/doubao" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        subprocess.run([*cmd, "--out", str(directory)], check=True)
        a.doubao_csv = directory / "messages.csv"
    if not a.doubao_csv and (a.local or a.doubao_only):
        default = doubao.import_dir(Path.home().resolve()) / "messages.csv"
        if default.is_file() and default.with_name("summary.json").is_file():
            a.doubao_csv = default
    if a.doubao_csv:
        a.doubao_csv = a.doubao_csv.expanduser().absolute()
        folder = a.doubao_csv.parent
        header = folder / "summary.json"
        if a.doubao_csv.name != "messages.csv" or not a.doubao_csv.is_file() or a.doubao_csv.resolve() != a.doubao_csv:
            raise SystemExit("需要完整的 messages.csv。")
        if header.exists():
            from doubao_export import verify, Invalid
            if header.resolve() != header or not header.is_file():
                raise SystemExit("豆包汇总路径无效。")
            try:
                meta = json.loads(header.read_bytes())
            except ValueError:
                raise SystemExit("豆包汇总文件无法解析，请核对导出。") from None
            if not isinstance(meta, dict):
                raise SystemExit("豆包汇总文件格式不兼容。")
            if meta.get("format") == 1:
                try:
                    result = verify(folder)
                except Invalid:
                    raise SystemExit("豆包导出未通过一致性检查。") from None
                if result["scope"] != "all" or result["list_only"]:
                    raise SystemExit("不能将试导或指定会话当作全年数据，请提供完整导出。")
    with tempfile.TemporaryDirectory(prefix="ai-yearbook-") as root:
        scratch = Path(root).resolve()
        env = clean_env(scratch)
        with tempfile.TemporaryDirectory(dir=scratch) as stage:
            report, audit = prepare(a, Path(stage))
        print("本人发言", audit["messages"], "活跃天数", audit["activeDays"], flush=True)
        python, mode = runtime(a, env)
        out.mkdir(parents=True, mode=0o700)
        (out / "coverage.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf8")
        print(out, flush=True)
        # The renderer receives aggregate data only, never source paths, IDs or raw prompts.
        def render(python, mode):
            print("正在导出", {"live":"九宫格与实况", "png":"九宫格", "browser":"九宫格（系统浏览器）",
                              "html":"离线 HTML"}[mode], flush=True)
            return subprocess.run(
                [str(python), "-B", "-E", "-s", "-X", "utf8", "-m", "yearbook", str(out), mode],
                input=json.dumps(report).encode(), env=env, cwd=BASE, stderr=subprocess.DEVNULL,
            ).returncode
        result = render(python, mode)
        if result and mode == "browser" and not (out / "高清图").exists():
            print("系统浏览器未完成渲染，正在检查备用环境。")
            python, mode = runtime(a, env, use_browser=False)
            result = render(python, mode)
        if result:
            print("未通过导出检查。请核对浏览器、中文字体、磁盘空间和实况工具。")
            if (out / "index.html").is_file():
                print("已保留离线预览", out / "index.html")
            raise SystemExit(2)
        print("离线预览", out / "index.html")
        if mode != "html":
            print("九张高清图", out / "九宫格.zip")
        if (a.live and mode != "live") or (not a.html_only and mode == "html"):
            raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as err:
        reason = str(err) if type(err) in (ValueError, RuntimeError) and str(err).startswith(
            ("演示数据", "所选年份", "请选择", "指定的豆包表", "指定的元宝数据")) else type(err).__name__
        raise SystemExit("生成未完成，请检查来源、权限和环境。 " + reason) from None
