"""Offline regression checks. Invented conversations only; no client, account, or network access."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from doubao_desktop import Source
from doubao_export import write_archive, verify, Invalid
from doubao_wire import WS
from agent_observatory.doubao import collect_doubao


CHAT = dict(conversation_id="123", updated=2, title="演示/聊天", conversation_type="3")
EMPTY = dict(CHAT, conversation_id="456", updated=1, title="空对话")


def row(idx, text, role="我"):
    return dict(conversation_id="123", msg_index=str(idx), message_id=str(idx),
                ts=str(1735689600+idx), sender=role, content_type="9999", block_types="10000", text=text)


class FakeSource(Source):
    def __init__(self, batches):
        self.batches = iter(batches)
        self.queries = []

    def request(self, **kwargs):
        self.queries.append(kwargs)
        return next(self.batches)


class Workflow(unittest.TestCase):
    def test_paging_and_integrity(self):
        source = FakeSource([
            dict(more=True, rows=[CHAT], next="7"), dict(more=False, rows=[CHAT, EMPTY]),
            dict(more=False, rows=[]),
            dict(more=True, rows=[row(3, "回答", "豆包"),row(2,"[附件]")]),
            dict(more=False, rows=[row(2,"[附件]"),row(1,'第一行，带"引号"\n第二行')]),
        ])
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            dest = base / "export"
            dest.mkdir()
            report = write_archive(dest, source.conversations(None), source.messages, "all", "desktop", False)
            self.assertEqual(report["messages_total"], 3)
            self.assertEqual(report["empty_conversations"], 1)
            self.assertEqual(report["visible_user_messages"], 1)
            self.assertEqual(source.queries[-1]["anchor"], 1)
            table = dest/"messages.csv"
            records, meta = collect_doubao(path=table)
            self.assertEqual(len(records), 1)
            self.assertEqual(meta["skipped_placeholders"], 1)
            self.assertIn("第二行",records[0]["content"])
            self.assertNotIn("第二行", (dest/"summary.json").read_text(encoding="utf8"))
            self.assertFalse((dest/"raw").exists())
            def call(*args):
                return subprocess.run([sys.executable,"-I","-B",str(HERE/"doubao_export.py"),*args],
                                      capture_output=True,timeout=15)
            trial = base/"trial"
            self.assertEqual(call("--from-csv",table,"--limit","1","--out",trial).returncode,0)
            self.assertEqual(verify(trial)["scope"],"recent")
            again = base/"again"
            self.assertEqual(call("--from-csv",trial/"messages.csv","--out",again).returncode,0)
            self.assertEqual(verify(again)["scope"],"recent")
            self.assertNotEqual(call("--from-csv",table,"--out",trial).returncode,0)
            index = base/"list"
            self.assertEqual(call("--from-csv",table,"--list","--out",index).returncode,0)
            self.assertTrue(verify(index)["list_only"])
            self.assertFalse((index/"messages.csv").exists())
            selection = base/"selected"
            self.assertEqual(call("--from-csv",table,"--conv","456","--out",selection).returncode,0)
            self.assertEqual(verify(selection)["messages_total"],0)
            missing = base/"missing"
            self.assertNotEqual(call("--from-csv",table,"--conv","42","--out",missing).returncode,0)
            self.assertFalse(missing.exists())
            next((dest/"chats").glob("*.txt")).write_bytes(b"altered")
            with self.assertRaises(Invalid):
                verify(dest)

    def test_stalled_pages_and_conflicting_message(self):
        repeated = dict(more=True, rows=[CHAT], next="1")
        with self.assertRaises(Invalid):
            FakeSource([repeated,repeated]).conversations(None)
        with self.assertRaises(Invalid):
            FakeSource([dict(more=True, rows=[])]).messages(CHAT)
        with self.assertRaises(Invalid):
            FakeSource([dict(more=False, rows=[row(1,"甲"),row(1,"乙")])]).messages(CHAT)

    def test_loopback_only(self):
        for url in ("ws://example.invalid/devtools/page/1", "ws://127.0.0.1:1234/devtools/browser/1",
                    "ws://127.0.0.1:1235/devtools/page/1"):
            with self.assertRaises(ConnectionError):
                WS(url,1234)

    @unittest.skipUnless(shutil.which("node"),"optional Node check for browser projection")
    def test_projection(self):
        stub = r"""
global.location={protocol:"doubao:",hostname:"doubao-chat",pathname:"/chat"};
global.document={readyState:"complete",scripts:[{src:"external",textContent:"aid:111111"},{src:"",textContent:"{aid:123456}"}]};
const assert=require("node:assert/strict");
let messages=[], calls=0;
global.fetch=async (url,options)=>{
  calls++;
  const {cmd,uplink_body:u}=JSON.parse(options.body);
  const list=cmd===3200;
  assert.ok([3100,3200].includes(cmd));
  assert.equal(url,"https://www.doubao.com/im/chain/"+(list?"recent_conv":"single")+"?aid=123456&device_platform=web&samantha_web=1");
  const r=list ? {cells:[{conversation:{conversation_id:"123",update_time:42}}]}
               : {messages};
  return {ok:true,json:async()=>({status_code:0,downlink_body:{
    [Object.keys(u)[0].replace("_uplink","_downlink")]:{...r,has_more:false}}})};
};
(async()=>{
 assert.equal((await readDoubao({kind:"chats",cursor:0})).rows.length,1);
 location.protocol="chrome:";
 document.scripts[1].textContent='{"aid": "123456"}';
 assert.equal((await readDoubao({kind:"chats",cursor:0})).rows.length,1);
 const m={message_id:"1",user_type:1,index_in_conv:1,create_time:1735689600,content_type:9999};
 messages=[{...m,content_block:[
  {block_type:10040,content:{text_block:{text:"hidden"}}},
  {block_type:10052,content:{attachment_block:{attachments:[{name:"hidden"}]}}},
  {block_type:10000,content:{text_block:{text:"正文"}}}]},
  {...m,content_type:1,content:JSON.stringify({text:"旧版",file:"hidden"})},
  {...m,content_type:20,content:"hidden",ext:{brief:"hidden"}}];
 const data=await readDoubao({kind:"messages",cid:"123"});
 assert.ok(!JSON.stringify(data).includes("hidden"));
 assert.deepEqual(data.rows.map(r=>r.text),["[附件]\n正文","旧版","[内容卡片]"]);
 assert.equal(calls,3);
 messages=[
  {...m,content_block:[{block_type:10052,content:{attachment_block:{attachments:[
    {type:1,name:"hidden"},{type:1,file:"hidden"}]}}}]},
  {...m,content:"hidden",content_block:[{block_type:10040},{block_type:10000,
    content:{text_block:{text:"正文第一段"}}},{block_type:10000,content:{text_block:{text:"正文第二段"}}},
    {block_type:2074,content:{creation_block:{creations:[{type:2}]}}}]},
  {...m,content_type:20,content:JSON.stringify({entities:[{entity_content:{image:"hidden"}}]})},
  {...m,content_type:67,ext:{brief:"摘要"}},
  {...m,content_type:100,ext:{brief:"https://hidden.invalid/"}},
  {...m,content_block:[{block_type:10040}],ext:{brief:"hidden"}},
 ];
 const cards=await readDoubao({kind:"messages",cid:"123"});
 assert.deepEqual(cards.rows.map(r=>r.text),["[图片]\n[图片]","正文第一段\n正文第二段\n[生成视频]",
   "[图片]","摘要","[卡片]","[过程信息]"]);
 messages=[{...m,content_type:800}];
 assert.equal((await readDoubao({kind:"messages",cid:"123"})).error,"incomplete");
 document.scripts.length=1;
 assert.equal((await readDoubao({kind:"chats",cursor:0})).error,"app_config");
 location.protocol="https:";
 assert.equal((await readDoubao({kind:"chats",cursor:0})).error,"shape");
 assert.equal(calls,5);
})().catch(()=>process.exit(1));
"""
        js=(HERE/"doubao_read.js").read_text(encoding="utf8")
        subprocess.run(["node","-"], input=(js+stub).encode(),check=True,timeout=15)


if __name__ == "__main__":
    unittest.main()
