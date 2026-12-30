"""Agent 的定義, 以及各 provider 的 CLI 指令."""
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from .streams import AgyStream, ClaudeStream, CodexStream, Stream


@dataclass(frozen=True)
class Agent:
    name: str  # 聊天室中的名字
    provider: str
    model: str
    effort: str | None  # None 代表這個 model 不能設定 effort
    command: tuple[str, ...]
    stream: Callable[..., Stream]  # 以 (prompt, folder, session) 建立解析輸出的物件
    resume_flag: str | None = None  # 續接 session 時加在指令最後的參數
    folder_flag: str | None = None  # 用來指定可存取資料夾的參數. None 代表 CLI 以 cwd 為準

    @property
    def cli(self):
        return self.command[0]

    @property
    def path(self):
        """CLI 的完整路徑, 未安裝時是 None."""
        return shutil.which(self.cli)


def build_agent(name, provider, model, effort):
    """執行時的 cwd 是對話的資料夾, 權限只開放編輯該資料夾."""
    define = partial(Agent, name, provider, model, effort)
    choice = ("--model", model, *(("--effort", effort) if effort else ()))
    if provider == "claude":
        return define(
            ("claude", "-p", "--restricted", "--strict-mcp-config",
             "--tools", "Read,Write,Edit,Glob,Grep",
             "--permission-mode", "acceptEdits", "--output-format", "stream-json",
             "--verbose", "--include-partial-messages", *choice),
            ClaudeStream, resume_flag="--resume")
    if provider == "codex":
        # codex exec --json 沒有逐字輸出, app-server 才有.
        # model, effort, sandbox 和續接都在 CodexStream 以 JSON-RPC 設定, 不需要參數
        return define(("codex", "app-server"), partial(CodexStream, model=model, effort=effort))
    if provider == "antigravity":
        return define(
            ("agy", "--sandbox", "--mode", "accept-edits",
             "--input-format", "stream-json", "--output-format", "stream-json", *choice),
            AgyStream, resume_flag="--conversation", folder_flag="--add-dir")
    raise ValueError(f"不支援的 provider:{provider}")
