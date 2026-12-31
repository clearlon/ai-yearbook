"""Read the signed-in user's Yuanbao sidebar and the detail pages opened from it."""
import json
import re
import sys
import time
from urllib.parse import urlsplit

from agent_observatory import yuanbao

ORIGIN = "https://yuanbao.tencent.com"
ITEM = (".yb-recent-conv-list__item[dt-agent-id][dt-cid]:visible, "
        "aside a[href^='/chat/']:visible, nav a[href^='/chat/']:visible")
DETAIL = re.compile(r"/api/(?:v\d+/)?(?:user/agent/)?conversation/(?:v\d+/)?detail(?:/v\d+)?/?")
LINK = re.compile(r"/chat/([A-Za-z0-9_-]{1,128})/([A-Za-z0-9_-]{1,128})/?")
SCAN = """items => items.filter(e => e.getClientRects().length).map(e =>
    e.hasAttribute("dt-cid") ? "/chat/"+e.getAttribute("dt-agent-id")+"/"+e.getAttribute("dt-cid")
    : new URL(e.href).pathname)"""
SCROLL = """el => {
    for (let box=el.parentElement; box && box !== document.body; box=box.parentElement) {
        if (box.scrollHeight > box.clientHeight && /(auto|scroll)/.test(getComputedStyle(box).overflowY)) {
            const y=box.scrollTop;
            box.scrollTop += Math.max(1, Math.floor(box.clientHeight * .75));
            return box.scrollTop > y;
        }
    }
    return false;
}"""


def site(url):
    u = urlsplit(url)
    return u.scheme == "https" and u.netloc == "yuanbao.tencent.com"


def sidebar(page, limit=None, login_ms=180000, pause_ms=650):
    from playwright.sync_api import Error
    result = {}
    items = page.locator(ITEM)
    deadline = time.monotonic() + login_ms / 1000
    while True:
        try:
            if site(page.url) and any(LINK.fullmatch(u) for u in items.evaluate_all(SCAN)):
                break
        except Error:
            # The page can navigate while login completes.
            if page.is_closed():
                raise
        if time.monotonic() >= deadline:
            raise ValueError("no_visible_history")
        page.wait_for_timeout(min(500, login_ms))
    idle = 0
    for _ in range(2000):
        if not site(page.url):
            raise ValueError("left_site")
        before = len(result)
        for path in items.evaluate_all(SCAN):
            match = LINK.fullmatch(path)
            if match:
                result.setdefault(match[2], path)
                if limit and len(result) >= limit:
                    return result
        moved = items.first.evaluate(SCROLL, timeout=4000)
        idle = idle + 1 if not moved and len(result) == before else 0
        if idle >= 3:
            return result
        page.wait_for_timeout(pause_ms)
    raise ValueError("sidebar_limit")


def read_history(context, limit=None, login_ms=180000, pause_ms=650, detail_ms=20000):
    listing = context.new_page()
    listing.goto(ORIGIN + "/", wait_until="domcontentloaded", timeout=45000)
    links = sidebar(listing, limit, login_ms, pause_ms)
    rows = []
    stats = {"files": 0, "read_errors": 0, "skipped_nontext": 0}
    for cid, path in links.items():
        page = context.new_page()
        try:
            def is_detail(response):
                return site(response.url) and bool(DETAIL.fullmatch(urlsplit(response.url).path))
            with page.expect_response(is_detail, timeout=detail_ms) as detail:
                page.goto(ORIGIN + path, wait_until="domcontentloaded", timeout=detail_ms)
            reply = detail.value
            if (not site(page.url) or urlsplit(page.url).path.rstrip("/") != path.rstrip("/")
                    or not reply.ok):
                raise ValueError("incomplete_detail")
            batch, counts = yuanbao.parse(reply.json(), expected=cid)
            if counts["read_errors"]:
                raise ValueError("incomplete_history")
            rows.extend(batch)
            for key in stats:
                stats[key] += counts[key]
        finally:
            page.close()
        listing.wait_for_timeout(pause_ms)
    if not rows:
        raise ValueError("empty_history")
    return rows, stats


def collect(limit=None):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        try:
            ctx = browser.new_context(accept_downloads=False, locale="zh-CN")
            return read_history(ctx, limit)
        finally:
            browser.close()


def send_result():
    trial = sys.argv[2] == "test"
    try:
        rows, info = collect(5 if trial else None)
    except ValueError as error:
        failures = {"no_visible_history": 10, "sidebar_limit": 11, "empty_history": 12,
                    "incomplete_detail": 13, "incomplete_history": 14, "conversation mismatch": 15,
                    "unknown Yuanbao document": 16}
        raise SystemExit(failures.get(str(error), 1)) from None
    info["prompts"] = len(rows)
    print(json.dumps(([] if trial else rows, info)))
