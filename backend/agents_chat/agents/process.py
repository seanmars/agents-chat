"""執行 agent CLI. 這個模組不知道聊天室的狀態, 進度以 callback 回報."""
import os
import re
import signal
import subprocess
import tempfile
import threading
from collections import deque

from ..config import TIMEOUT
from ..prompts import clean_reply

SESSION_LOST = re.compile(
    r"no conversation found|no rollout found|conversation \S+ not found", re.I)


class SessionLost(RuntimeError):
    """CLI 找不到要續接的 session. 這時 agent 還沒開始工作, 可以安全重試."""


def run_agent(agent, prompt, folder, session, on_start, on_text):
    """在 folder 執行一次 CLI, 回傳 (發言, session ID). 有 session 時續接該 session.

    on_start(proc) 在 CLI 啟動後呼叫一次, 呼叫端可以用 kill_tree 中止.
    on_text(text) 在發言內容變動時呼叫, text 是到目前為止的完整發言."""
    exe = agent.path
    if exe is None:
        raise RuntimeError(f"找不到指令 {agent.cli},請確認已安裝,並重開終端機再啟動")
    stream = agent.stream(prompt, folder, session)
    resume = [agent.resume_flag, session] if session and agent.resume_flag else []
    access = [agent.folder_flag, str(folder)] if agent.folder_flag else []
    folder.mkdir(parents=True, exist_ok=True)
    # stderr 寫入暫存檔, 避免 pipe 塞滿時卡住 CLI
    with tempfile.TemporaryFile() as err_file:
        proc = subprocess.Popen(
            [exe, *agent.command[1:], *access, *resume],
            cwd=folder, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=err_file,
            text=True, encoding="utf-8", errors="replace",
            start_new_session=os.name != "nt")
        on_start(proc)
        tail, timed_out = _read(proc, stream, on_text)
        err_file.seek(0)
        err = err_file.read().decode("utf-8", "replace").strip()
    if timed_out and not stream.done:
        raise RuntimeError(f"超過 {TIMEOUT} 秒沒有回應")
    stream.finish()
    # app-server 在發言完成後才由我們關閉, 它的 exit code 和發言無關
    failed = proc.returncode != 0 and not (stream.keep_stdin and stream.done)
    if failed or stream.error:
        detail = "\n".join(x for x in (stream.error, err) if x) or "".join(tail).strip()
        if session and SESSION_LOST.search(detail):
            raise SessionLost(detail)
        raise RuntimeError(f"exit code {proc.returncode}:{detail[-600:] or '沒有任何輸出'}")
    reply = clean_reply(agent.name, stream.text)
    if not reply:
        raise RuntimeError("沒有任何輸出。" + err[-400:])
    return reply, stream.session


def kill_tree(proc):
    """中止 CLI 和它的所有子行程."""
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


def _read(proc, stream, on_text):
    """邊讀輸出邊回報發言內容, 直到 CLI 結束. 回傳 (最後幾行輸出, 是否逾時)."""
    tail = deque(maxlen=20)
    timed_out = threading.Event()

    def expire():
        timed_out.set()
        kill_tree(proc)

    timer = threading.Timer(TIMEOUT, expire)
    timer.daemon = True
    timer.start()
    try:
        _write_stdin(proc, stream.opening(), close=not stream.keep_stdin)
        for line in proc.stdout:
            tail.append(line)
            before = stream.text
            answer = stream.feed(line)
            if answer:
                _write_stdin(proc, answer, close=False)
            if stream.text != before:
                on_text(stream.text)
            if stream.done and stream.keep_stdin:
                break
        if stream.keep_stdin:
            _write_stdin(proc, "", close=True)  # app-server 讀到 EOF 就會結束
            try:
                proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                kill_tree(proc)
        proc.wait()
    finally:
        timer.cancel()
        kill_tree(proc)
        proc.stdout.close()
    return tail, timed_out.is_set()


def _write_stdin(proc, text, close):
    """CLI 可能提早結束. 這時寫入會失敗, 錯誤原因由輸出和 exit code 判斷."""
    try:
        proc.stdin.write(text)
        proc.stdin.flush()
    except OSError:
        pass
    if close:
        try:
            proc.stdin.close()
        except OSError:
            pass
