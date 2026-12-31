"""Mac desktop export. Only two read requests, only projected chat fields leave the page."""
from __future__ import annotations
from contextlib import contextmanager
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

from doubao_export import Invalid, require, identifier, clock
from doubao_wire import WS

APP = Path("/Applications/Doubao.app")
EXE = APP / "Contents/MacOS/Doubao"
CHAT = "doubao://doubao-chat/chat"
MAX_ANCHOR = 9007199254740991
SCRIPT = Path(__file__).with_name("doubao_read.js")


def running():
    # Only match Doubao's own executable, never read command-line arguments or user data.
    command = ["/bin/ps", "-axo", "pid=,ppid=,comm="]
    lines = subprocess.check_output(command, text=True, errors="replace").splitlines()
    return {int(pid): (int(ppid), path) for pid, ppid, path in
            (line.strip().split(None, 2) for line in lines if len(line.strip().split(None, 2)) == 3)
            if path.startswith(str(APP) + "/")}


def main_pids():
    return [pid for pid, (_, path) in running().items() if path == str(EXE)]


def owns_listener(proc, port):
    if proc.poll() is not None:
        return False
    command = ["/usr/sbin/lsof","-nP",f"-iTCP:{port}","-sTCP:LISTEN","-Fpn"]
    result = subprocess.run(command, capture_output=True, text=True, timeout=5)
    if result.returncode:
        return False
    processes = running()
    linked = False
    for line in result.stdout.splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
            while pid in processes and pid != proc.pid:
                pid = processes[pid][0]
            require(pid == proc.pid, "端口不属于本次启动的豆包，已中止。")
        if line.startswith("n"):
            require(line[1:] in (f"127.0.0.1:{port}", f"[::1]:{port}"), "监听地址不是本机回环，已中止。")
            linked = True
    return linked


def target(proc, port):
    require(owns_listener(proc, port), "未找到本次启动的本机豆包。")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/json/list")
        resp = conn.getresponse()
        require(resp.status == 200)
        pages = json.loads(resp.read(2_000_000))
    finally:
        conn.close()
    for page in pages:
        if page.get("type") == "page" and page.get("url","").split("?",1)[0].split("#",1)[0] == CHAT:
            return WS(page["webSocketDebuggerUrl"], port)
    return None


def await_ready(proc, port):
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        require(proc.poll() is None, "豆包启动失败，请确认版本和当前登录用户。")
        if owns_listener(proc, port):
            try:
                ws = target(proc, port)
                if ws:
                    return ws
            except (OSError, http.client.HTTPException):
                pass
        time.sleep(0.6)
    raise Invalid("没有就绪的豆包聊天页。请先正常打开豆包确认账号可用。")


def quit_normally():
    res = subprocess.run(["/usr/bin/osascript","-e",'tell application id "com.bot.pc.doubao" to quit'],
                         capture_output=True, timeout=20)
    require(res.returncode == 0, "无法正常退出豆包，请先自行保存工作并退出。")
    for _ in range(40):
        if not main_pids():
            return
        time.sleep(0.3)
    raise Invalid("豆包仍在运行，已取消导出，未强制结束。")


def closed(port):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) != 0


@contextmanager
def desktop(restart):
    require(sys.platform == "darwin" and EXE.is_file() and APP.resolve() == APP,
            "桌面导出仅支持 Mac 的 /Applications/Doubao.app。可改用已有导出表。")
    opened = main_pids()
    require(not opened or restart, "豆包正在运行。先保存工作并退出，或经本人同意后使用 --restart。")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = ws = None
    try:
        if opened:
            quit_normally()
        proc = subprocess.Popen([str(EXE), "--remote-debugging-address=127.0.0.1",
                                 f"--remote-debugging-port={port}"], cwd="/",
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True)
        ws = await_ready(proc, port)
        time.sleep(2)
        yield Source(ws)
    finally:
        if ws:
            ws.close()
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                raise Invalid("临时豆包未正常退出，请关闭应用并检查本机端口。") from None
        if proc:
            for _ in range(25):
                if closed(port):
                    break
                time.sleep(.3)
            require(closed(port), "临时端口仍在监听，请先正常退出豆包。")
            print("本次临时端口已关闭。", flush=True)
        if opened and not main_pids():
            subprocess.run(["/usr/bin/open","-g","-a",str(APP)], check=True, capture_output=True)
            for _ in range(25):
                if main_pids():
                    break
                time.sleep(.3)
            require(main_pids(), "豆包未自动恢复，请正常打开应用。")
            print("已恢复正常启动。", flush=True)


class Source:
    def __init__(self, ws):
        self.ws = ws
        self.js = SCRIPT.read_text(encoding="utf8")
        self.seq = 0

    def read(self, query):
        self.seq += 1
        query["sequence"] = str(uuid.uuid4())
        expr = "(" + self.js + ")(" + json.dumps(query, ensure_ascii=True) + ")"
        self.ws.send(json.dumps(dict(id=self.seq, method="Runtime.evaluate",
                                     params=dict(expression=expr, awaitPromise=True, returnByValue=True,
                                                 userGesture=False, silent=True))))
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            response = json.loads(self.ws.recv(deadline-time.monotonic()))
            if response.get("id") != self.seq:
                continue
            answer = response.get("result", {}).get("result", {}).get("value")
            require(isinstance(answer, dict), "聊天页未能完成查询。未复制任何登录信息。")
            return answer
        raise Invalid("聊天页读取超时。")

    def request(self, **kwargs):
        for attempt in range(3):
            time.sleep(.25 if not attempt else 2 ** attempt)
            batch = self.read(dict(kwargs))
            if "error" not in batch:
                require(isinstance(batch.get("rows"), list) and isinstance(batch.get("more"), bool))
                return batch
            code = batch["error"]
            if code not in ("timeout","network","busy","ready"):
                if code == "incomplete":
                    raise Invalid("豆包返回简版消息，可能缺少正文块。已停止导出，请检查客户端兼容性。")
                if code == "app_config":
                    raise Invalid("豆包页面缺少可识别的应用编号，或客户端参数已变更。")
                if code in ("account", "refused"):
                    raise Invalid("桌面端没有授权读取聊天列表，请确认本人已登录且客户端版本受支持。")
                raise Invalid("聊天页数据格式与当前版本不匹配，未导出。")
        raise Invalid("豆包当前不可用，请检查网络或稍后重试。")

    def conversations(self, limit):
        cursor = 0
        cursors, seen, chats = set(), set(), []
        for _ in range(2000):
            batch = self.request(kind="chats", cursor=cursor)
            for item in batch["rows"]:
                cid = identifier(item["conversation_id"])
                if cid not in seen:
                    seen.add(cid)
                    chats.append(item)
            if not batch["more"] or (limit and len(chats) >= limit):
                return sorted(chats, key=lambda c: int(c["updated"]), reverse=True)
            cursors.add(str(cursor))
            cursor = identifier(batch["next"])
            require(cursor not in cursors and int(cursor) > 0, "会话分页游标停滞，已取消导出。")
        raise Invalid("会话分页超出安全上限，未截断发布。")

    def messages(self, chat):
        anchor = MAX_ANCHOR
        rows = {}
        for _ in range(5000):
            batch = self.request(kind="messages", cid=identifier(chat["conversation_id"]),
                                 ctype=int(identifier(chat["conversation_type"])), anchor=anchor)
            for row in batch["rows"]:
                row["conversation_id"] = chat["conversation_id"]
                row["time"] = clock(row["ts"])
                mid = identifier(row["message_id"])
                require(mid not in rows or rows[mid] == row, "同一消息的内容发生变化，已中止。")
                rows[mid] = row
            if not batch["more"]:
                return list(rows.values())
            require(batch["rows"], "消息分页缺失。")
            nxt = min(int(identifier(r["msg_index"])) for r in batch["rows"]) - 1
            require(0 <= nxt < anchor, "消息分页游标停滞。")
            anchor = nxt
        raise Invalid("消息分页超出安全上限，未截断发布。")
