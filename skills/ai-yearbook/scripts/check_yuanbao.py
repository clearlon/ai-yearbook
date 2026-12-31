"""Tencent Yuanbao integration tests. Generated data only, no real accounts or network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from agent_observatory import yuanbao, inventory
from agent_observatory.sources import SOURCE_INVENTORY


def sample(cid, ts=1735660800):
    return {"conversationId": cid, "convs": [
        {"speaker": "human", "index": 0, "createTime": ts, "speechesV2": [
            {"content": [{"type": "text", "msg": "TEST_PRIVATE"},
                         {"type": "image", "msg": "ignore"}, {"type": "text", "msg": "正文"}]}]},
        {"speaker": "ai", "index": 1, "createTime": ts, "displayPrompt": "ignore"},
        {"speaker": "user", "index": 2, "createTime": 1735660900000, "displayPrompt": "第二句"},
        {"speaker": "human", "index": 3, "createTime": ts, "speechesV2": [
            {"content": [{"type": "file", "msg": "ignore"}]}]}]}


class Offline(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.raw = self.home / ".local/share/ai-yearbook/yuanbao"
        self.raw.mkdir(parents=True)
        self.file = self.raw / "chat.json"
        self.file.write_text(json.dumps({"data": sample("cid")}), encoding="utf8")

    def test_native_and_zip(self):
        self.assertIn("yuanbao", SOURCE_INVENTORY)
        with ZipFile(self.raw / "other.zip", "w") as z:
            z.writestr("nested/duplicate.json", json.dumps(sample("cid")))
            z.writestr("nested/other.json", json.dumps(sample("cid2")))
            z.writestr("image.jpg", b"ignored")
        rows, status = inventory.prepare(self.home)
        self.assertEqual(len(rows), 4)
        self.assertEqual(status["yuanbao"]["issues"], {})
        self.assertEqual(rows[0]["timestamp"], "2024-12-31T16:00:00Z")
        self.assertEqual(rows[0]["content"], "TEST_PRIVATE\n正文")
        self.assertNotIn("ignore", str(rows))

    def test_incomplete_and_other_formats(self):
        doc = sample("broken")
        del doc["convs"][0]["createTime"]
        rows, info = yuanbao.parse(doc)
        self.assertEqual(len(rows), 1)
        self.assertEqual(info["read_errors"], 1)
        doc = {"id":"session","metadata":{"platform":"yuanbao"},
               "messages":[{"role":"user","timestamp":"2025-01-03T11:21:00+08:00",
                            "content":{"text":"可见文字"}}]}
        self.assertEqual(yuanbao.parse(doc)[0][0]["content"], "可见文字")
        del doc["metadata"]
        with self.assertRaises(ValueError):
            yuanbao.parse(doc)
        self.file.write_text("invalid", encoding="utf8")
        self.assertEqual(yuanbao.collect_yuanbao(self.home)[1]["read_errors"], 1)

    def test_partial_and_skipped(self):
        doc = sample("bad")
        doc["hasMore"] = True
        doc["convs"][3]["displayPrompt"] = "[图片]"
        self.file.write_text(json.dumps(doc), encoding="utf8")
        rows, status = inventory.prepare(self.home, only_yuanbao=True)
        self.assertEqual(len(rows), 2)
        self.assertEqual(status["yuanbao"]["skipped_nontext"], 1)
        self.assertEqual(status["yuanbao"]["issues"], {"unreadable": 1})
        doc["convs"][0]["createTime"] = "invalid"
        self.assertEqual(len(yuanbao.parse(doc)[0]), 1)
        with ZipFile(self.raw / "safe.zip", "w") as z:
            for folder in ("attachments/", "assets/", "../", "attachments\\"):
                z.writestr(folder + "ignored.json", json.dumps(sample("ignore")))
            z.writestr("normal.json", json.dumps(sample("normal")))
        self.assertEqual(len(yuanbao.collect_yuanbao(self.home, self.raw / "safe.zip")[0]), 2)

    def test_isolated_report(self):
        env = {**os.environ, "HOME":str(self.home), "USERPROFILE":str(self.home)}
        out = self.home / "report"
        def run(*args):
            return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(HERE / "run.py"),
                "--year","2025","--offline","--html-only","--output",str(out),*args],
                capture_output=True, env=env, timeout=20)
        self.assertNotEqual(run("--demo","--yuanbao",str(self.file)).returncode,0)
        self.assertNotEqual(run("--export-yuanbao").returncode,0)
        self.assertNotEqual(run("--check-yuanbao").returncode,0)
        self.assertNotEqual(run("--yuanbao-only", "--yuanbao", str(self.raw / "absent.json")).returncode,0)
        self.assertFalse(out.exists())
        result = run("--yuanbao-only","--yuanbao",str(self.file))
        self.assertEqual(result.returncode,0,result.stderr)
        coverage = json.loads((out / "coverage.json").read_bytes())
        self.assertEqual(set(coverage["sources"]),{"yuanbao"})
        self.assertEqual(coverage["messages"],2)
        self.assertEqual(coverage["activeDays"],1)
        html = (out / "index.html").read_text(encoding="utf8")
        self.assertIn("腾讯元宝",html)
        self.assertIn("phase-icon-yuanbao",html)
        self.assertNotIn("TEST_PRIVATE",html + str(coverage) + str(result.stdout))


class Web(unittest.TestCase):
    def test_virtual_sidebar(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("Playwright required for browser tests")
        from yuanbao_web import read_history
        from urllib.parse import urlsplit
        visits = []
        # Virtual list recycles nodes, and repeats the last entry on the next screen.
        template = """<main style="overflow:auto;height:100px">
        <section style="height:330px;position:relative"><div style="position:sticky;top:0"></div></section>
        </main><a href="/chat/agent/unrelated">irrelevant</a><script>
        const list = document.querySelector('main'), div=document.querySelector('div');
        function show() {
           const page = Math.min(3,Math.floor(list.scrollTop/75));
           div.innerHTML = [page*2, page*2+1, page*2+2].map(i =>
             '<div class="yb-recent-conv-list__item" dt-agent-id="agent" dt-cid="item-'+i+'">Demo</div>').join('');
        }
        list.onscroll=show; show();
        </script>"""
        state = {"mode":"ok"}
        def serve(route):
            url = urlsplit(route.request.url)
            if url.netloc != "yuanbao.tencent.com":
                route.abort()
            elif url.path == "/":
                route.fulfill(content_type="text/html", body=template)
            elif url.path.startswith("/chat/"):
                visits.append(url.path.split("/")[-1])
                route.fulfill(content_type="text/html", body="""<script>
                  fetch('/api/user/agent/conversation/v2/detail',{method:'POST'});
                </script>""")
            elif url.path.endswith("/detail"):
                if state["mode"] == "denied":
                    route.fulfill(status=403,body="denied")
                else:
                    cid = "wrong" if state["mode"] == "mismatch" else visits[-1]
                    doc = sample(cid)
                    if state["mode"] == "truncated":
                        doc["hasMoreBefore"] = True
                    route.fulfill(json={"data":doc})
            else:
                route.abort()

        with sync_playwright() as p:
            b = p.chromium.launch()
            try:
                def collect(limit=None):
                    ctx=b.new_context(service_workers="block")
                    ctx.route("**/*", serve)
                    try:
                        return read_history(ctx, limit, login_ms=1000, pause_ms=55, detail_ms=2500)
                    finally:
                        ctx.close()
                rows, meta = collect(5)
                self.assertEqual(visits, [f"item-{i}" for i in range(5)])
                self.assertEqual((len(rows),meta["files"]),(10,5))
                visits.clear()
                rows, meta = collect()
                self.assertEqual(visits, [f"item-{i}" for i in range(9)])
                self.assertEqual((len(rows),meta["files"]),(18,9))
                with tempfile.TemporaryDirectory() as root:
                    from collections import Counter
                    from datetime import date
                    from yearbook.model import aggregate
                    rows, status = inventory.prepare(Path(root).resolve(), only_yuanbao=True,
                                                     yuanbao_web=(rows, meta))
                    counts = Counter()
                    report = aggregate(rows, 2025, date(2025, 12, 31), counts)
                    self.assertEqual(sum(report["days"]), 18)
                    self.assertEqual(inventory.summarize(status, counts)["yuanbao"]["status"], "partial")
                for mode in ("denied", "mismatch", "truncated"):
                    state["mode"] = mode
                    with self.assertRaises(ValueError):
                        collect(1)
            finally:
                b.close()


if __name__ == "__main__":
    unittest.main()
