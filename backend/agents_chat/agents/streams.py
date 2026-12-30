"""逐行解析各 CLI 的輸出."""
import json


class Stream:
    """逐行解析 CLI 的輸出. text 是目前這則發言, 結束時就是正式回覆.

    agent 使用工具時會有多則發言, 新的一則會取代前一則.
    每行是一個 JSON 物件. 子類別實作 on_event."""
    keep_stdin = False  # True 代表要和 CLI 雙向溝通, 送出 prompt 後不關閉 stdin

    def __init__(self, prompt, folder, session=None):
        self.prompt = prompt
        self.folder = folder  # agent 可讀寫的資料夾
        self.resume = session  # 要續接的 session
        self.text = ""
        self.session = None
        self.error = ""
        self.done = False  # CLI 已回報這次發言結束

    def opening(self):
        """啟動後寫入 stdin 的內容."""
        return self.prompt

    def feed(self, line):
        """處理一行輸出, 回傳要寫入 stdin 的內容."""
        try:
            event = json.loads(line)
        except ValueError:
            return ""
        return (self.on_event(event) or "") if isinstance(event, dict) else ""

    def finish(self):
        """輸出結束時呼叫."""
        if not self.done and not self.error:
            self.error = "CLI 沒有完成這次發言"


class ClaudeStream(Stream):
    def on_event(self, e):
        if e.get("type") == "stream_event" and not e.get("parent_tool_use_id"):
            event = e.get("event") or {}
            delta = event.get("delta") or {}
            if event.get("type") == "message_start":
                self.text = ""
            elif delta.get("type") == "text_delta":
                self.text += delta.get("text") or ""
        elif e.get("type") == "result":
            self.done = True
            self.text, self.session = e.get("result") or "", e.get("session_id")
            if e.get("is_error"):
                self.error = (self.text or "\n".join(map(str, e.get("errors") or []))
                              or f"claude 狀態:{e.get('subtype')}")


class AgyStream(Stream):
    step = None

    def opening(self):
        return json.dumps({"event": "user", "message": {"content": self.prompt}}) + "\n"

    def on_event(self, e):
        if e.get("event") == "step_update":
            step = e.get("step_update") or {}
            if step.get("step_type") == "agent_response" and step.get("text_delta"):
                if step.get("step_index") != self.step:
                    self.step, self.text = step.get("step_index"), ""
                self.text += step["text_delta"]
        elif e.get("event") == "result":
            result = e.get("result") or {}
            self.done = True
            self.text, self.session = result.get("response") or "", result.get("conversation_id")
            if result.get("status") != "SUCCESS":
                self.error = result.get("error") or f"agy 狀態:{result.get('status')}"


class CodexStream(Stream):
    """codex app-server 的 JSON-RPC: initialize -> thread/start 或 resume -> turn/start."""
    keep_stdin = True
    item = None

    def __init__(self, prompt, folder, session=None, *, model, effort):
        super().__init__(prompt, folder, session)
        self.model = model
        self.effort = effort

    @staticmethod
    def message(**data):
        return json.dumps(data) + "\n"

    def opening(self):
        thread = {"cwd": str(self.folder), "model": self.model,
                  "sandbox": "workspace-write", "approvalPolicy": "never"}
        if self.resume:
            thread.update(threadId=self.resume, excludeTurns=True)
        client = {"name": "agents-chat", "title": None, "version": "1"}
        return (self.message(id=1, method="initialize",
                             params={"clientInfo": client, "capabilities": None})
                + self.message(method="initialized")
                + self.message(id=2, params=thread,
                               method="thread/resume" if self.resume else "thread/start"))

    def on_event(self, e):
        method, params = e.get("method"), e.get("params") or {}
        if method is None:  # 我們送出的 request 的回應
            if "error" in e:
                self.error, self.done = (e["error"] or {}).get("message") or "codex 錯誤", True
            elif e.get("id") == 2:
                self.session = e["result"]["thread"]["id"]
                return self.message(id=3, method="turn/start", params={
                    "threadId": self.session, "effort": self.effort,
                    "input": [{"type": "text", "text": self.prompt, "text_elements": []}]})
            return ""
        if "id" in e:  # codex 要求核准或輸入. 聊天室無法回答, 直接拒絕才不會卡住
            return self.message(id=e["id"], error={"code": -32601, "message": "not supported"})
        if params.get("threadId") != self.session:  # 例如 subagent 的 thread
            return ""
        item = params.get("item") or {}
        if method == "item/agentMessage/delta":
            if params.get("itemId") != self.item:
                self.item, self.text = params.get("itemId"), ""
            self.text += params.get("delta") or ""
        elif method == "item/completed" and item.get("type") == "agentMessage":
            self.item, self.text = item.get("id"), item.get("text") or ""
        elif method == "turn/completed":
            turn = params.get("turn") or {}
            self.done = True
            if turn.get("status") != "completed":
                self.error = ((turn.get("error") or {}).get("message")
                              or f"codex 狀態:{turn.get('status')}")
        return ""
