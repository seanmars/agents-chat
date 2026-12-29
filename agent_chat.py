#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///
"""Claude、Codex、Gemini agent chat room (本機網頁版)。

用法:
  uv run agent_chat.py

會自動開啟 http://127.0.0.1:8765,按 Ctrl+C 結束。
前提: claude、codex、agy (Antigravity CLI) 已安裝並登入。
若使用舊版 Gemini CLI,加上 --gemini-cli gemini。
所有對話存在同資料夾的 agent_chats/chats.db (SQLite)。
三個 agent 都可以讀寫同資料夾的 workspace/。
"""
import argparse
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

NAMES = ["Claude", "Codex", "Gemini"]
USER = "使用者"
TIMEOUT = 600  # 每次發言的秒數上限
MAX_CHAIN = 20
DATA_DIR = Path(__file__).resolve().parent / "agent_chats"
WORKSPACE = Path(__file__).resolve().parent / "workspace"  # agent 可讀寫的資料夾
MENTION = re.compile(
    r"(?<![A-Za-z0-9._%+-])@(claude|codex|gemini|all|全部)(?![A-Za-z0-9_-])", re.I)


def find_mentions(text):
    """依出現順序回傳被 @ 的 agent。@all 代表全部。"""
    found = []
    for tag in MENTION.findall(text):
        tag = tag.lower()
        names = NAMES if tag in ("all", "全部") else [tag.capitalize()]
        found += [n for n in names if n not in found]
    return found


# ---------- 呼叫 CLI ----------

def build_commands(gemini_cli):
    """各 CLI 的指令。執行時的 cwd 是 WORKSPACE,權限只開放編輯該資料夾。"""
    gemini = (["agy", "--sandbox", "--mode", "accept-edits",
               "--add-dir", str(WORKSPACE), "--input-format", "stream-json",
               "--output-format", "stream-json"]
              if gemini_cli == "agy" else ["gemini", "--approval-mode", "auto_edit"])
    return {
        "Claude": ["claude", "-p", "--restricted", "--strict-mcp-config",
                   "--tools", "Read,Write,Edit,Glob,Grep",
                   "--permission-mode", "acceptEdits"],
        "Codex": ["codex", "exec", "--sandbox", "workspace-write", "--ephemeral",
                  "--skip-git-repo-check", "-"],
        "Gemini": gemini,
    }


def parse_agy(stdout):
    result = None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("event") == "result":
            result = event.get("result") or {}
    if result is None:
        raise RuntimeError("agy 沒有回傳結果。" + stdout.strip()[-400:])
    if result.get("status") != "SUCCESS":
        raise RuntimeError(result.get("error") or f"agy 狀態:{result.get('status')}")
    return (result.get("response") or "").strip()


def kill_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def make_prompt(name, messages, may_mention):
    others = [n for n in NAMES if n != name]
    log = "\n\n".join(f"[{m['who']}]\n{m['text']}" for m in messages
                      if m["kind"] == "msg")
    if may_mention:
        rule = (f"想請另一位接著回應時,可以在發言中寫 @{others[0]} 或 @{others[1]};"
                "沒有必要就不要 @ 任何人。")
    else:
        rule = "不要在發言中使用 @ 符號標記其他人。"
    return (
        f"你是 {name},正在一個群組聊天室,成員有使用者、{'、'.join(others)} 和你。\n"
        "下方是到目前為止的完整對話,所有成員都看得到。\n\n"
        "規則:用繁體中文與台灣用語,技術名詞保留英文;簡潔直接;"
        "回應其他人的具體論點,不同意就直說並給理由;"
        f"需要時可以讀取和寫入共用資料夾 {WORKSPACE} 內的檔案(所有成員共用),不要存取其他位置,改了檔案就在發言中說明;"
        f"只輸出你的發言內容,不要加上自己的名字。{rule}\n\n"
        f"=== 對話開始 ===\n{log}\n=== 對話結束 ===\n\n"
        f"現在輪到你({name})發言:"
    )


# ---------- SQLite ----------

class Store:
    """對話的存取。所有方法都要在持有 Room.cond 時呼叫。"""

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS chats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                who TEXT NOT NULL,
                text TEXT NOT NULL,
                kind TEXT NOT NULL,
                time TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat_id, id);
        """)

    def create(self, first_text, when=None):
        title = " ".join(MENTION.sub(" ", first_text).split())[:40] or "未命名對話"
        with self.db:
            return self.db.execute("INSERT INTO chats(title, updated) VALUES (?, ?)",
                                   (title, when or now())).lastrowid

    def add(self, chat, who, text, kind="msg", when=None):
        when = when or now()
        with self.db:
            self.db.execute(
                "INSERT INTO messages(chat_id, who, text, kind, time) VALUES (?,?,?,?,?)",
                (chat, who, text, kind, when))
            self.db.execute("UPDATE chats SET updated = ? WHERE id = ?", (when, chat))

    def delete(self, chat):
        with self.db:
            self.db.execute("DELETE FROM chats WHERE id = ?", (chat,))

    def exists(self, chat):
        return self.db.execute("SELECT 1 FROM chats WHERE id = ?",
                               (chat,)).fetchone() is not None

    def chats(self):
        return [dict(x) for x in self.db.execute(
            "SELECT id, title, updated FROM chats ORDER BY updated DESC, id DESC")]

    def messages(self, chat):
        return [dict(x) for x in self.db.execute(
            "SELECT who, text, kind, time FROM messages WHERE chat_id = ? ORDER BY id",
            (chat,))]

    def search(self, query):
        """找標題或內容含有關鍵字的對話,附上最近一則符合的片段。"""
        like = "%" + re.sub(r"([\\%_])", r"\\\1", query) + "%"
        rows = self.db.execute("""
            SELECT c.id, c.title, c.updated, m.who, m.text FROM chats c
            LEFT JOIN messages m ON m.id = (
                SELECT max(id) FROM messages
                WHERE chat_id = c.id AND text LIKE ? ESCAPE '\\')
            WHERE m.id IS NOT NULL OR c.title LIKE ? ESCAPE '\\'
            ORDER BY c.updated DESC, c.id DESC LIMIT 100""", (like, like))
        found = []
        for row in rows:
            item = {k: row[k] for k in ("id", "title", "updated")}
            if row["text"]:
                text = " ".join(row["text"].split())
                at = max(0, text.lower().find(query.lower()) - 15)
                item["snippet"] = (f"{'你' if row['who'] == USER else row['who']}:"
                                   f"{'…' if at else ''}{text[at:at + 60]}")
            found.append(item)
        return found


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ---------- 聊天室狀態 ----------

class Run:
    """單一對話目前的執行狀態。"""

    def __init__(self):
        self.queue = []
        self.current = None
        self.proc = None
        self.chain_left = 0
        self.epoch = 0      # 停止或刪除時 +1,讓進行中的回覆作廢
        self.active = False


class Room:
    def __init__(self, commands):
        self.commands = commands
        self.cond = threading.Condition()
        self.version = 0
        self.runs = {}
        DATA_DIR.mkdir(exist_ok=True)
        self.store = Store(DATA_DIR / "chats.db")
        self._import_old()

    def _import_old(self):
        """把舊版的 current.json 搬進 SQLite,原檔改名保留。"""
        old = DATA_DIR / "current.json"
        if not old.exists():
            return
        try:
            messages = json.loads(old.read_text(encoding="utf-8"))
            day = datetime.fromtimestamp(old.stat().st_mtime).strftime("%Y-%m-%d ")
            if messages:
                chat = self.store.create(messages[0]["text"])
                for m in messages:
                    self.store.add(chat, m["who"], m["text"], m["kind"],
                                   day + m["time"] + ":00")
            old.replace(DATA_DIR / "current.json.imported")
        except (ValueError, KeyError, TypeError) as err:
            print(f"舊對話 current.json 無法匯入,已略過:{err!r}")

    # 以下方法要在持有 self.cond 時呼叫
    def _changed(self):
        self.version += 1
        self.cond.notify_all()

    def _abort(self, chat):
        run = self.runs.get(chat)
        if run is None:
            return
        run.epoch += 1
        run.queue.clear()
        run.chain_left = 0
        run.current = None
        proc, run.proc = run.proc, None
        if proc:
            kill_tree(proc)

    # 給網頁呼叫
    def send(self, chat, text, chain):
        with self.cond:
            if chat is None:
                chat = self.store.create(text)
            elif not self.store.exists(chat):
                raise KeyError(chat)
            self.store.add(chat, USER, text)
            run = self.runs.setdefault(chat, Run())
            run.queue += [n for n in find_mentions(text) if n not in run.queue]
            run.chain_left = chain
            if run.queue and not run.active:
                run.active = True
                threading.Thread(target=self._work, args=(chat, run), daemon=True).start()
            self._changed()
            return chat

    def stop(self, chat):
        with self.cond:
            self._abort(chat)
            self._changed()

    def stop_all(self):
        with self.cond:
            for chat in self.runs:
                self._abort(chat)

    def delete(self, chat):
        with self.cond:
            self._abort(chat)
            self.runs.pop(chat, None)
            self.store.delete(chat)
            self._changed()

    def search(self, query):
        with self.cond:
            return self.store.search(query)

    def snapshot(self, chat, since):
        """有變化才立刻回傳,否則最多等 20 秒 (long polling)。"""
        with self.cond:
            self.cond.wait_for(lambda: self.version != since, timeout=20)
            run = self.runs.get(chat) or Run()
            busy = {c for c, x in self.runs.items() if x.current or x.queue}
            return {
                "version": self.version,
                "chat": chat if chat is not None and self.store.exists(chat) else None,
                "chats": [{**c, "busy": c["id"] in busy} for c in self.store.chats()],
                "messages": self.store.messages(chat),
                "current": run.current,
                "queue": run.queue[:],
                "missing": [n for n in NAMES
                            if shutil.which(self.commands[n][0]) is None],
            }

    # 每個對話各有一條執行緒;同一對話內一次一位,後發言的看得到先發言的內容
    def _work(self, chat, run):
        while True:
            with self.cond:
                if not run.queue:
                    run.active = False
                    return
                name = run.queue.pop(0)
                run.current = name
                epoch = run.epoch
                prompt = make_prompt(name, self.store.messages(chat), run.chain_left > 0)
                self._changed()
            try:
                text, kind = self._ask(name, prompt, run, epoch), "msg"
            except Exception as err:  # 單一 agent 失敗不影響聊天室
                text, kind = str(err), "error"
            with self.cond:
                if epoch != run.epoch:
                    continue
                run.current = run.proc = None
                self.store.add(chat, name, text, kind)
                if kind == "msg":
                    for other in find_mentions(text):
                        if (other != name and other not in run.queue
                                and run.chain_left > 0):
                            run.queue.append(other)
                            run.chain_left -= 1
                self._changed()

    def _ask(self, name, prompt, run, epoch):
        cmd = self.commands[name]
        exe = shutil.which(cmd[0])
        if exe is None:
            raise RuntimeError(f"找不到指令 {cmd[0]},請確認已安裝,並重開終端機再啟動")
        is_agy = cmd[0] == "agy"
        if is_agy:
            prompt = json.dumps({"event": "user", "message": {"content": prompt}}) + "\n"
        WORKSPACE.mkdir(exist_ok=True)
        proc = subprocess.Popen(
            [exe] + cmd[1:], cwd=WORKSPACE, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
            start_new_session=os.name != "nt")
        with self.cond:
            stale = epoch != run.epoch
            if not stale:
                run.proc = proc
        if stale:
            kill_tree(proc)
        try:
            out, err = proc.communicate(prompt, timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            proc.communicate()
            raise RuntimeError(f"超過 {TIMEOUT} 秒沒有回應")
        if proc.returncode != 0:
            detail = (err.strip() + "\n" + out.strip()).strip()[-600:]
            raise RuntimeError(f"exit code {proc.returncode}:{detail or '沒有任何輸出'}")
        reply = parse_agy(out) if is_agy else out.strip()
        reply = re.sub(rf"^\[?{name}\]?\s*[::\n]\s*", "", reply)
        if not reply:
            raise RuntimeError("沒有任何輸出。" + err.strip()[-400:])
        return reply


# ---------- 網頁 ----------

PAGE = r"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agents Chat Room</title>
<style>
:root{color-scheme:light dark;
 --bg:#f4f6f5;--panel:#fff;--ink:#1b2422;--dim:#5d6a67;--line:#d5dcda;
 --Claude:#b0492a;--Codex:#1f6f5c;--Gemini:#2f5fc4;--me:#1b2422;--err:#b3261e}
@media(prefers-color-scheme:dark){:root{
 --bg:#141a19;--panel:#1c2422;--ink:#e6ecea;--dim:#98a6a2;--line:#33403d;
 --Claude:#f09a7a;--Codex:#6cc9b0;--Gemini:#8fb2ff;--me:#e6ecea;--err:#ff9a92}}
*{box-sizing:border-box}
body{margin:0;height:100dvh;display:flex;background:var(--bg);
 color:var(--ink);font:16px/1.7 "Microsoft JhengHei UI","PingFang TC","Noto Sans TC",system-ui,sans-serif}
button,select,textarea{font:inherit;color:inherit}
button{cursor:pointer;background:none;border:1px solid var(--line);border-radius:6px;padding:4px 12px}
button:hover:not(:disabled){border-color:var(--dim)}
button:disabled{opacity:.45;cursor:default}
:focus-visible{outline:2px solid var(--Gemini);outline-offset:1px}
#side{width:270px;flex:none;display:flex;flex-direction:column;background:var(--panel);border-right:1px solid var(--line)}
#side .top{display:grid;gap:8px;padding:10px 12px;border-bottom:1px solid var(--line)}
#find{width:100%;padding:4px 10px;background:var(--bg);border:1px solid var(--line);border-radius:6px;font:inherit;color:inherit}
#list{flex:1;overflow-y:auto;padding:6px;margin:0;list-style:none}
#list li{display:flex;align-items:center;border-radius:6px}
#list li.on{background:var(--bg)}
#list li:not(.on):hover{background:color-mix(in srgb,var(--bg) 55%,transparent)}
#list button{border:0}
.open{flex:1;min-width:0;text-align:left;padding:7px 10px;line-height:1.4}
.open b,.open small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.open b{font-weight:500}.on .open b{font-weight:700}
.open small,#none{font-size:13px;color:var(--dim)}
#none{padding:8px 10px}
.del{font-size:13px;color:var(--dim);padding:4px 8px;opacity:0}
li:hover .del,li.on .del,.del:focus-visible,.del.sure{opacity:1}
.del.sure{color:var(--err);font-weight:700}
#room{flex:1;min-width:0;display:flex;flex-direction:column}
#toggle{display:none}
@media(max-width:760px){#toggle{display:block}#side{position:fixed;inset:0 auto 0 0;z-index:5;width:min(300px,85vw);
 visibility:hidden;transform:translateX(-100%)}.nav #side{visibility:visible;transform:none;box-shadow:0 0 0 100vmax #0006}
 .del{opacity:1}}
header{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:10px 20px;
 border-bottom:1px solid var(--line);background:var(--panel)}
#seats{display:flex;flex-wrap:wrap;gap:8px;flex:1}
.seat{font-weight:600;color:var(--c)}
.seat small{font-weight:400;color:var(--dim);margin-left:6px}
.seat.on{border-color:var(--c)}
main{flex:1;overflow-y:auto;padding:24px 20px}
#log{max-width:900px;margin:0 auto}
.row{display:grid;grid-template-columns:92px minmax(0,1fr);gap:20px;padding:14px 0;border-top:1px solid var(--line)}
.row:first-child{border-top:0}
.who{font-weight:700;color:var(--c)}
.who time{display:block;font-weight:400;font-size:13px;color:var(--dim)}
.body{white-space:pre-wrap;overflow-wrap:anywhere;max-width:44em}
.body pre{white-space:pre;overflow-x:auto;background:var(--bg);border:1px solid var(--line);
 border-radius:6px;padding:10px;margin:6px 0;font-size:14px;line-height:1.5}
.body code{font-family:Consolas,monospace;font-size:.92em}
.at{font-weight:700;color:var(--c)}
.error .body{color:var(--err)}
.wait .body{color:var(--dim)}
#empty{color:var(--dim);max-width:36em}
footer{border-top:1px solid var(--line);background:var(--panel);padding:12px 20px 16px}
#box{max-width:900px;margin:0 auto;position:relative}
textarea{display:block;width:100%;min-height:56px;max-height:220px;resize:none;padding:10px 12px;
 background:var(--bg);border:1px solid var(--line);border-radius:6px}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:8px;font-size:14px;color:var(--dim)}
.bar .gap{flex:1}
select{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:4px 6px}
#send{background:var(--ink);color:var(--panel);border-color:var(--ink);padding:5px 20px}
#menu{position:absolute;bottom:100%;left:0;margin-bottom:6px;min-width:200px;background:var(--panel);
 border:1px solid var(--line);border-radius:8px;padding:4px;box-shadow:0 6px 20px #0003}
#menu div{padding:5px 12px;border-radius:5px;cursor:pointer;font-weight:600;color:var(--c)}
#menu div[aria-selected=true]{background:var(--bg)}
#net{color:var(--err)}
[hidden]{display:none!important}
@media(max-width:600px){.row{grid-template-columns:1fr;gap:2px}.who time{display:inline;margin-left:8px}}
</style></head><body>
<nav id="side" aria-label="對話列表"><div class="top"><button id="new">開新對話</button>
<input id="find" type="search" placeholder="搜尋對話" aria-label="搜尋對話"></div><ul id="list"></ul></nav>
<div id="room"><header><button id="toggle">對話列表</button><div id="seats"></div><span id="net" role="status" hidden>與程式的連線中斷</span>
<button id="export">匯出 Markdown</button></header>
<main id="main"><div id="log" aria-live="polite"></div></main>
<footer><div id="box">
<div id="menu" role="listbox" hidden></div>
<textarea id="text" aria-label="訊息" placeholder="輸入訊息,用 @ 指定誰回應"></textarea>
<div class="bar"><label>Agent 互相 @ 接話
<select id="chain"><option value="0">關閉</option><option value="4">最多 4 次</option>
<option value="8">最多 8 次</option><option value="16">最多 16 次</option></select></label>
<span class="gap"></span><button id="stop" disabled>停止</button><button id="send">送出</button></div>
</div></footer></div>
<script>
const NAMES=["Claude","Codex","Gemini"],$=id=>document.getElementById(id);
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e};
const color=n=>`var(--${NAMES.includes(n)?n:"me"})`;
let state={version:-1,chats:[],messages:[],queue:[],current:null,missing:[]},drawn=0;
let chat=+location.hash.slice(1)||null,first=chat===null,results=null,sure=null,abort=new AbortController();

// 只用 textContent 組出內容,agent 的輸出不會被當成 HTML 執行
function inline(parent,text){
  const re=/`([^`\n]+)`|\*\*([^*\n]+)\*\*|(?<![A-Za-z0-9._%+-])@(claude|codex|gemini|all|全部)(?![A-Za-z0-9_-])/gi;
  let last=0,m;
  while(m=re.exec(text)){
    parent.append(text.slice(last,m.index));last=re.lastIndex;
    if(m[1])parent.append(el("code","",m[1]));
    else if(m[2])parent.append(el("strong","",m[2]));
    else{const a=el("span","at",m[0]);const n=m[3][0].toUpperCase()+m[3].slice(1).toLowerCase();
      a.style.setProperty("--c",color(n));parent.append(a)}
  }
  parent.append(text.slice(last));
}
function body(text){
  const b=el("div","body");
  text.split(/```[^\n]*\n([\s\S]*?)```/).forEach((part,i)=>{
    if(i%2)b.append(el("pre","",part.replace(/\n$/,"")));else inline(b,part)});
  return b;
}
function row(who,time,content,cls=""){
  const r=el("div","row "+cls),w=el("div","who",who==="使用者"?"你":who);
  r.style.setProperty("--c",color(who));if(time)w.append(el("time","",time.slice(5,16).replace("-","/")));
  r.append(w,content);return r;
}
function render(){
  const main=$("main"),log=$("log"),atEnd=main.scrollHeight-main.scrollTop-main.clientHeight<80;
  if(state.messages.length<drawn){log.textContent="";drawn=0}
  log.querySelector(".wait")?.remove();$("empty")?.remove();
  for(;drawn<state.messages.length;drawn++){
    const m=state.messages[drawn];
    log.append(row(m.who,m.time,body(m.kind==="error"?"發言失敗:"+m.text:m.text),m.kind));
  }
  if(!drawn){const e=el("p","","輸入主題並 @ 想聽的對象,例如「@all 三人團隊適合用 microservices 嗎?」。沒有 @ 任何人時,訊息只會留在紀錄裡,之後被點名的 agent 都會讀到。");e.id="empty";log.append(e)}
  if(state.current)log.append(row(state.current,"",el("div","body","思考中…"),"wait"));
  $("seats").replaceChildren(...NAMES.map(n=>{
    const b=el("button","seat"+(state.current===n?" on":""),"@"+n);b.style.setProperty("--c",color(n));
    const s=state.missing.includes(n)?"未安裝":state.current===n?"思考中":state.queue.includes(n)?"排隊中":"";
    if(s)b.append(el("small","",s));b.onclick=()=>insert(n);return b}));
  $("export").disabled=!state.messages.length;drawList();
  $("stop").disabled=!state.current&&!state.queue.length;
  if(atEnd)main.scrollTop=main.scrollHeight;
}
function drawList(){
  const items=results||state.chats;
  $("list").replaceChildren(...items.map(c=>{
    const li=el("li",c.id===chat?"on":""),open=el("button","open"),busy=state.chats.find(x=>x.id===c.id)?.busy;
    open.append(el("b","",c.title),el("small","",busy?"回應中…":c.snippet||c.updated.slice(0,16).replaceAll("-","/")));
    open.title=c.title;open.onclick=()=>go(c.id);
    const del=el("button","del"+(sure===c.id?" sure":""),sure===c.id?"確定刪除":"刪除");
    del.onclick=async()=>{
      if(sure!==c.id){sure=c.id;drawList();document.querySelector(".sure")?.focus();return}
      sure=null;if(await post("/api/delete",{chat:c.id})){if(results)results=results.filter(x=>x.id!==c.id);if(chat===c.id)go(null);else drawList()}
    };
    li.append(open,del);return li}));
  if(!items.length){const li=el("li","",results?"找不到符合的對話":"還沒有對話");li.id="none";$("list").append(li)}
}
// 切換對話;id 為 null 代表尚未送出第一則訊息的新對話
function go(id){
  chat=id;first=false;history.replaceState(null,"",id?"#"+id:location.pathname);
  $("log").textContent="";drawn=0;document.body.classList.remove("nav");
  Object.assign(state,{version:-1,messages:[],queue:[],current:null});
  render();$("text").focus();abort.abort();
}
async function poll(){
  for(;;){
    abort=new AbortController();const id=chat;
    try{const r=await fetch(`/api/state?since=${state.version}${id?"&chat="+id:""}`,{signal:abort.signal});if(!r.ok)throw 0;
      const next=await r.json();if(id!==chat)continue;
      const fresh=state.version<0;state=next;$("net").hidden=true;
      if(id&&next.chat===null){go(null);continue}
      if(first&&next.chats.length){go(next.chats[0].id);continue}
      first=false;render();if(fresh)$("main").scrollTop=$("main").scrollHeight}
    catch(e){if(e.name==="AbortError")continue;
      $("net").hidden=false;state.version=-1;await new Promise(r=>setTimeout(r,2000))}
  }
}
const post=(path,data={})=>fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)})
  .then(r=>{if(!r.ok)throw 0;return r.json()}).catch(()=>{$("net").hidden=false;return false});

const text=$("text"),menu=$("menu");let pick=0,options=[];
const before=()=>text.value.slice(0,text.selectionStart).match(/(^|[^A-Za-z0-9._%+-])@([A-Za-z]*)$/);
function insert(name){
  const m=before(),end=text.selectionStart,start=m?end-m[2].length-1:end;
  text.setRangeText("@"+name+" ",start,end,"end");menu.hidden=true;text.focus();
}
function suggest(){
  text.style.height="auto";text.style.height=Math.min(text.scrollHeight+2,220)+"px";
  const m=before();options=m?[...NAMES,"all"].filter(n=>n.toLowerCase().startsWith(m[2].toLowerCase())):[];
  pick=0;drawMenu();
}
function drawMenu(){
  menu.hidden=!options.length;
  menu.replaceChildren(...options.map((n,i)=>{const d=el("div","","@"+n+(n==="all"?"(全部)":""));
    d.setAttribute("role","option");d.setAttribute("aria-selected",i===pick);d.style.setProperty("--c",color(n));
    d.onmousedown=e=>{e.preventDefault();insert(n)};return d}));
}
let sending=false;
async function send(){
  const value=text.value.trim(),from=chat;if(!value||sending)return;
  sending=true;text.value="";suggest();
  const r=await post("/api/send",{chat:from,text:value,chain:+$("chain").value});sending=false;
  if(!r){if(!text.value)text.value=value;return}
  if(from===null&&chat===null)go(r.chat);
  $("main").scrollTop=$("main").scrollHeight;
}
text.oninput=suggest;text.onblur=()=>menu.hidden=true;
text.onkeydown=e=>{
  if(e.isComposing||e.keyCode===229)return; // 注音等輸入法選字時不送出
  if(!menu.hidden){
    if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();
      pick=(pick+(e.key==="ArrowDown"?1:-1)+options.length)%options.length;return drawMenu()}
    if(e.key==="Enter"||e.key==="Tab"){e.preventDefault();return insert(options[pick])}
    if(e.key==="Escape"){menu.hidden=true;return}
  }
  if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send()}
};
$("send").onclick=send;$("stop").onclick=()=>post("/api/stop",{chat});
$("new").onclick=()=>go(null);
$("toggle").onclick=e=>{e.stopPropagation();document.body.classList.add("nav")};
$("room").addEventListener("click",()=>document.body.classList.remove("nav"));
document.addEventListener("click",e=>{if(sure!==null&&!e.target.closest(".del")){sure=null;drawList()}},true);
let timer;
$("find").oninput=()=>{clearTimeout(timer);timer=setTimeout(async()=>{
  const q=$("find").value.trim();if(!q){results=null;return drawList()}
  try{const r=await fetch("/api/search?q="+encodeURIComponent(q));if(!r.ok)throw 0;const found=await r.json();
    if(q===$("find").value.trim()){results=found;drawList()}}catch{$("net").hidden=false}},200)};
$("export").onclick=()=>{
  const title=state.chats.find(c=>c.id===chat)?.title||"對話";
  const md=`# ${title}\n\n`+state.messages.map(m=>`## ${m.who} (${m.time.slice(0,16)})\n\n${m.text}\n`).join("\n");
  const a=el("a");a.href=URL.createObjectURL(new Blob([md],{type:"text/markdown"}));
  a.download=title.replace(/[\\/:*?"<>|]/g," ").trim()+".md";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
try{$("chain").value=localStorage.getItem("chain")||"0"}catch{}
$("chain").onchange=()=>{try{localStorage.setItem("chain",$("chain").value)}catch{}};
text.focus();poll();
</script></body></html>
"""


def make_handler(room, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code, data, content_type="application/json"):
            raw = (data if isinstance(data, str)
                   else json.dumps(data, ensure_ascii=False)).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            try:
                self.wfile.write(raw)
            except ConnectionError:
                pass

        def allowed(self):
            # 擋掉其他網站偷偷呼叫這個本機服務
            origin = self.headers.get("Origin")
            return (self.headers.get("Host") in hosts
                    and (origin is None or origin.removeprefix("http://") in hosts))

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {"error": "forbidden"})
            url = urlsplit(self.path)
            path, query = url.path, parse_qs(url.query)
            if path == "/":
                return self.reply(200, PAGE, "text/html")
            if path == "/api/state":
                try:
                    chat = int(query["chat"][0]) if "chat" in query else None
                    since = int(query.get("since", ["-1"])[0])
                except ValueError:
                    return self.reply(400, {"error": "bad request"})
                return self.reply(200, room.snapshot(chat, since))
            if path == "/api/search":
                return self.reply(200, room.search(query.get("q", [""])[0].strip()))
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            if (not self.allowed()
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(403, {"error": "forbidden"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(size))
                chat = data.get("chat")
                chat = None if chat is None else int(chat)
                if self.path == "/api/send":
                    text = str(data["text"]).strip()
                    if not text:
                        raise ValueError("empty")
                    chain = max(0, min(int(data.get("chain", 0)), MAX_CHAIN))
                    return self.reply(200, {"chat": room.send(chat, text, chain)})
                if self.path == "/api/stop":
                    room.stop(chat)
                elif self.path == "/api/delete":
                    room.delete(chat)
                else:
                    return self.reply(404, {"error": "not found"})
            except (ValueError, KeyError, TypeError):
                return self.reply(400, {"error": "bad request"})
            self.reply(200, {"ok": True})

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows 的 reuse 會讓兩個程式同時佔用同一個 port
    allow_reuse_address = os.name != "nt"


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--gemini-cli", default="agy", choices=["agy", "gemini"])
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    room = Room(build_commands(args.gemini_cli))
    try:
        # 只綁定本機,同網路的其他裝置連不進來
        server = Server(("127.0.0.1", args.port), make_handler(room, args.port))
    except OSError:
        sys.exit(f"port {args.port} 已被使用,請改用 --port 8766")
    url = f"http://127.0.0.1:{args.port}"
    print(f"聊天室已啟動:{url}\n按 Ctrl+C 結束")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        room.stop_all()


if __name__ == "__main__":
    main()
