"""假的 agent CLI. 模擬 claude, codex, agy 的輸出格式.

用法: fake_cli.py <格式> <名字> <紀錄資料夾> [--add-dir 資料夾] [續接參數 session]

prompt 中最後一個 [[名字/選項: 內容]] 決定發言內容. 內容中的 (at) 會換成 @.
選項: slow 逐段輸出, draft 先送出一則會被取代的草稿, fail 以錯誤結束,
hang 送出內容後不結束, gate=<檔名> 等紀錄資料夾出現該檔案才繼續.
紀錄資料夾有 lost 檔案時, 續接 session 會失敗."""
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path


def emit(data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def read_message():
    return json.loads(sys.stdin.readline())


class Claude:
    lost = "No conversation found with session ID"
    folder = None  # 以參數或 JSON-RPC 指定的資料夾
    model = effort = None  # 以 JSON-RPC 指定

    def __init__(self, session):
        self.session = session

    def prompt(self):
        return sys.stdin.read()

    def begin(self, session):
        self.session = session

    def start(self, index):
        emit({"type": "stream_event", "event": {"type": "message_start"}})

    def delta(self, index, text):
        emit({"type": "stream_event", "event": {
            "type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}})

    def end(self, text):
        emit({"type": "result", "result": text, "session_id": self.session})


class Agy(Claude):
    lost = "conversation abc not found"

    def prompt(self):
        return read_message()["message"]["content"]

    def start(self, index):
        pass

    def delta(self, index, text):
        emit({"event": "step_update", "step_update": {
            "step_type": "agent_response", "step_index": index, "text_delta": text}})

    def end(self, text):
        emit({"event": "result", "result": {
            "status": "SUCCESS", "response": text, "conversation_id": self.session}})


class Codex(Claude):
    lost = "no rollout found for thread"

    def prompt(self):
        read_message(), read_message()  # initialize, initialized
        thread = read_message()
        self.folder = thread["params"]["cwd"]
        self.model = thread["params"]["model"]
        self.session = thread["params"].get("threadId")
        if self.session and LOST.exists():
            return ""
        self.new = self.session or str(uuid.uuid4())
        emit({"id": 2, "result": {"thread": {"id": self.new}}})
        turn = read_message()["params"]
        self.effort = turn["effort"]
        return turn["input"][0]["text"]

    def begin(self, session):
        self.session = self.new

    def start(self, index):
        pass

    def delta(self, index, text):
        emit({"method": "item/agentMessage/delta", "params": {
            "threadId": self.session, "itemId": f"i{index}", "delta": text}})

    def end(self, text):
        emit({"method": "item/completed", "params": {"threadId": self.session, "item": {
            "type": "agentMessage", "id": "end", "text": text}}})
        emit({"method": "turn/completed", "params": {
            "threadId": self.session, "turn": {"status": "completed"}}})
        sys.stdin.read()  # app-server 讀到 EOF 才結束


for stream in (sys.stdin, sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8")
kind, name, folder, *rest = sys.argv[1:]
FOLDER = Path(folder)
LOST = FOLDER / "lost"

flags = dict(zip(rest[::2], rest[1::2]))
cli = {"claude": Claude, "agy": Agy, "codex": Codex}[kind](
    flags.get("--resume") or flags.get("--conversation"))
cli.folder = flags.get("--add-dir")
prompt = cli.prompt()
resumed = cli.session
record = FOLDER / f"{time.time_ns()}-{os.getpid()}.json"
record.with_suffix(".tmp").write_text(json.dumps(
    {"name": name, "args": rest, "resumed": resumed, "prompt": prompt,
     "cwd": os.getcwd(), "folder": cli.folder,
     "model": cli.model, "effort": cli.effort}), encoding="utf-8")
record.with_suffix(".tmp").replace(record)

if resumed and LOST.exists():
    if kind == "codex":
        emit({"id": 2, "error": {"message": cli.lost}})
        sys.stdin.read()
    sys.exit(cli.lost)
cli.begin(resumed or str(uuid.uuid4()))

# 和真正的 session 一樣, 續接時記得先前收到的內容
memory = FOLDER / f"session-{cli.session}.txt"
history = (memory.read_text(encoding="utf-8") if resumed else "") + prompt
memory.write_text(history, encoding="utf-8")

found = re.findall(rf"\[\[{name}((?:/[\w=-]+)*): (.*?)\]\]", history, re.S)
options, text = found[-1] if found else ("", f"{name} 收到")
options = options.split("/")[1:]
text = text.replace("(at)", "@")

if "draft" in options:
    cli.start(0)
    cli.delta(0, f"{name} 的草稿")
    time.sleep(0.3)
for option in options:
    if option.startswith("gate="):
        while not (FOLDER / option[5:]).exists():
            time.sleep(0.02)
if "fail" in options:
    sys.exit(text)
cli.start(1)
if "slow" in options:
    for i in range(0, len(text), 4):
        cli.delta(1, text[i:i + 4])
        time.sleep(0.25)
else:
    cli.delta(1, text)
if "hang" in options:
    time.sleep(60)
cli.end(text)
