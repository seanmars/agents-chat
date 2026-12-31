"""聊天室的狀態, 以及 agent 發言的排程."""
import threading
import time

from .agents import SessionLost, kill_tree, run_agent
from .config import USER
from .files import list_files, save_file
from .mentions import find_mentions, strip_mentions
from .prompts import clean_reply, make_prompt
from .store import now


STREAM_INTERVAL = 0.05  # stream 兩次更新的最短間隔秒數


class Busy(RuntimeError):
    """對話有執行中的 turn."""


class Turn:
    """一則使用者訊息觸發的全部發言. 要在持有 Room.cond 時存取.

    parts 是 part ID -> 發言. 更新時換成新的 dict, 所以用 is 就能判斷是否變動."""

    def __init__(self, message):
        self.id = f"turn-{message}"
        self.parts = {}
        self.done = False

    def add(self, who):
        self.parts[f"{len(self.parts) + 1}-{who}"] = {"who": who, "text": "", "status": "queued"}

    def start(self, who):
        """把排隊中的發言改為思考中, 回傳 part ID."""
        part = next(i for i, reply in self.parts.items()
                    if reply["who"] == who and reply["status"] == "queued")
        self.update(part, status="thinking")
        return part

    def update(self, part, **changes):
        self.parts[part] = {**self.parts[part], **changes}


class Run:
    """單一對話目前的執行狀態."""

    def __init__(self):
        self.queue = []
        self.running = {}  # 這一回合還在發言的 agent -> process (尚未啟動時是 None)
        self.parallel = True
        self.chain_left = 0
        self.epoch = 0  # 停止或刪除時 +1, 讓進行中的回覆作廢
        self.active = False
        self.turn = None  # 執行中的 Turn

    def enqueue(self, name):
        self.queue.append(name)
        self.turn.add(name)

    def end_turn(self):
        if self.turn:
            self.turn.done = True
            self.turn = None


def to_ui_messages(messages):
    """把資料庫的訊息轉成 AI SDK 的 UIMessage. 一則使用者訊息之後的發言屬於同一個 turn."""
    result = []
    turn = Turn(0)
    for m in messages:
        if m["who"] == USER:
            turn = Turn(m["id"])
            result.append({"id": f"m{m['id']}", "role": "user", "metadata": {"time": m["time"]},
                           "parts": [{"type": "text", "text": m["text"]}]})
            continue
        if not result or result[-1]["id"] != turn.id:
            result.append({"id": turn.id, "role": "assistant", "parts": []})
        result[-1]["parts"].append({"type": "data-reply", "id": f"m{m['id']}", "data": {
            "who": m["who"], "text": m["text"], "message": m["id"], "time": m["time"],
            "status": "done" if m["kind"] == "msg" else "error"}})
    return result


class Room:
    """agents 是參與聊天的 agent. 狀態和 store 都由 cond 保護.

    每個對話的 agent 只使用 workspace 中以對話 UUID 命名的子目錄, 對話之間不會互相干擾."""

    def __init__(self, agents, store, workspace):
        self.agents = {agent.name: agent for agent in agents}
        self.names = list(self.agents)
        self.store = store
        self.workspace = workspace
        self.cond = threading.Condition()
        self.runs = {}
        for chat in store.chats():  # 讓使用者在 agent 發言前就能放入檔案
            self._folder(chat["uuid"]).mkdir(parents=True, exist_ok=True)

    # ---------- 給 HTTP 層呼叫 ----------

    def list_agents(self):
        return [{"name": a.name, "installed": a.path is not None, "provider": a.provider,
                 "model": a.model, "effort": a.effort} for a in self.agents.values()]

    def list_chats(self, query=""):
        with self.cond:
            chats = self.store.search(query) if query else self.store.chats()
            busy = {chat for chat, run in self.runs.items() if run.turn}
            return [{**c, "busy": c["id"] in busy, "folder": str(self._folder(c["uuid"]))}
                    for c in chats]

    def create(self, text):
        """用文字產生標題, 建立對話和它的資料夾. 不存入訊息."""
        with self.cond:
            chat = self.store.create(strip_mentions(text, self.names))
            self._folder(self.store.uuid(chat)).mkdir(parents=True, exist_ok=True)
            return chat

    def history(self, chat):
        """對話不存在時產生 KeyError."""
        with self.cond:
            if not self.store.exists(chat):
                raise KeyError(chat)
            return to_ui_messages(self.store.messages(chat))

    def list_files(self, chat):
        """對話不存在時產生 KeyError."""
        return list_files(self._folder_of(chat))

    def save_file(self, chat, name, data):
        """回傳實際的檔名. 對話不存在時產生 KeyError."""
        return save_file(self._folder_of(chat), name, data)

    def send(self, chat, text, chain, parallel):
        """加入使用者的訊息並安排回應. 回傳新的 Turn, 沒有點名任何人時是 None.

        對話不存在時產生 KeyError, 有執行中的 turn 時產生 Busy."""
        with self.cond:
            if not self.store.exists(chat):
                raise KeyError(chat)
            if self.current_turn(chat):
                raise Busy(chat)
            message = self.store.add(chat, USER, text)
            run = self.runs.setdefault(chat, Run())
            names = find_mentions(text, self.names)
            if not names:
                return None
            run.turn = Turn(message)
            for name in names:
                run.enqueue(name)
            run.chain_left = chain
            run.parallel = parallel
            if not run.active:
                run.active = True
                threading.Thread(target=self._work, args=(chat, run), daemon=True).start()
            return run.turn

    def current_turn(self, chat):
        with self.cond:
            run = self.runs.get(chat)
            return run.turn if run else None

    def watch(self, turn):
        """逐一產生 (part ID, 發言), 直到 turn 結束. 先送出目前全部的 part, 之後只送有變動的."""
        sent = {}

        def changed():
            return [(i, reply) for i, reply in turn.parts.items() if sent.get(i) is not reply]

        while True:
            with self.cond:
                self.cond.wait_for(lambda: turn.done or changed())
                updates, done = changed(), turn.done
            yield from updates
            if done:
                return
            sent.update(updates)
            time.sleep(STREAM_INTERVAL)

    def stop(self, chat):
        with self.cond:
            self._abort(chat)
            self.cond.notify_all()

    def stop_all(self):
        with self.cond:
            for chat in self.runs:
                self._abort(chat)

    def delete(self, chat):
        """刪除對話. 資料夾有檔案時會保留, 因為檔案沒有備份."""
        with self.cond:
            self._abort(chat)
            self.runs.pop(chat, None)
            name = self.store.uuid(chat)
            self.store.delete(chat)
            self.cond.notify_all()
        if name:
            try:
                self._folder(name).rmdir()  # 只能刪除空的資料夾
            except OSError:
                pass

    def _folder(self, name):
        """對話的資料夾. name 是對話的 UUID."""
        return self.workspace / name

    def _folder_of(self, chat):
        with self.cond:
            name = self.store.uuid(chat)
        if name is None:
            raise KeyError(chat)
        return self._folder(name)

    # ---------- 以下方法要在持有 self.cond 時呼叫 ----------

    def _abort(self, chat):
        run = self.runs.get(chat)
        if run is None:
            return
        run.epoch += 1
        run.queue.clear()
        run.chain_left = 0
        running, run.running = run.running, {}
        run.end_turn()
        for proc in running.values():
            if proc:
                kill_tree(proc)

    # ---------- 背景執行緒 ----------

    def _work(self, chat, run):
        """每個對話各有一條執行緒, 以回合進行.

        平行模式一回合是排隊中的所有 agent, 依序模式一回合只有一位.
        同一回合讀到相同的對話, 下一回合才看得到彼此的發言."""
        while True:
            with self.cond:
                if not run.queue:
                    run.active = False
                    run.end_turn()
                    self.cond.notify_all()
                    return
                count = len(run.queue) if run.parallel else 1
                names, run.queue = run.queue[:count], run.queue[count:]
                run.running = dict.fromkeys(names)
                epoch = run.epoch
                messages = self.store.messages(chat)
                replies = []
                turns = [threading.Thread(
                    target=self._turn, daemon=True,
                    args=(chat, run, epoch, name, run.turn.start(name),
                          names, messages, replies))
                    for name in names]
                self.cond.notify_all()
            for turn in turns:
                turn.start()
            for turn in turns:
                turn.join()
            with self.cond:
                if epoch != run.epoch:
                    continue
                self._chain(run, replies)
                self.cond.notify_all()

    def _chain(self, run, replies):
        """把發言中 @ 到的其他 agent 排入下一回合. 要在持有 self.cond 時呼叫."""
        for name, text in replies:
            for other in find_mentions(text, self.names):
                if other != name and other not in run.queue and run.chain_left > 0:
                    run.enqueue(other)
                    run.chain_left -= 1

    def _turn(self, chat, run, epoch, name, part, together, messages, replies):
        """一位 agent 的發言. 完成後立刻顯示, 不等同一回合的其他人."""
        with self.cond:
            if epoch != run.epoch:
                return
            may_mention = run.chain_left > 0
            folder = self._folder(self.store.uuid(chat))
            provider = self.agents[name].provider
            session, seen = self.store.take_session(chat, name, provider)
        try:
            full = make_prompt(name, self.names, messages, may_mention, folder, together)
            if session:
                # 自己的發言已經在 session 裡, 只送其他人的新訊息
                unseen = [m for m in messages if m["id"] > seen and m["who"] != name]
                try:
                    text, session = self._ask(
                        name, make_prompt(name, self.names, unseen, may_mention, folder,
                                          together, resumed=True),
                        folder, run, epoch, part, session)
                except SessionLost:
                    text, session = self._ask(name, full, folder, run, epoch, part)
            else:
                text, session = self._ask(name, full, folder, run, epoch, part)
            kind = "msg"
        except Exception as err:  # 單一 agent 失敗不影響聊天室
            text, kind = str(err), "error"
        with self.cond:
            if epoch != run.epoch:
                return
            run.running.pop(name, None)
            when = now()
            message = self.store.add(chat, name, text, kind, when)
            run.turn.update(part, text=text, status="done" if kind == "msg" else "error",
                            message=message, time=when)
            if kind == "msg":
                replies.append((name, text))
                if session:
                    # 記錄回合開始時的位置, 同一回合其他人的發言才會在下次送出
                    self.store.save_session(chat, name, provider, session, messages[-1]["id"])
            self.cond.notify_all()

    def _ask(self, name, prompt, folder, run, epoch, part, session=None):
        """執行 agent, 並把進度寫入 run. run 的 epoch 改變後就不再寫入."""
        def on_start(proc):
            with self.cond:
                stale = epoch != run.epoch
                if not stale:
                    run.running[name] = proc
            if stale:
                kill_tree(proc)

        def on_text(text):
            with self.cond:
                if epoch == run.epoch:
                    run.turn.update(part, text=clean_reply(name, text), status="streaming")
                    self.cond.notify_all()

        return run_agent(self.agents[name], prompt, folder, session, on_start, on_text)
