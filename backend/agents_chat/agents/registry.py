"""支援的 agent, 以及各 CLI 的指令."""
import shutil
from dataclasses import dataclass

from .streams import AgyStream, ClaudeStream, CodexStream, Stream

NAMES = ["Claude", "Codex", "Gemini"]  # 所有支援的 agent, 實際參與的由啟動時選擇


@dataclass(frozen=True)
class Agent:
    name: str  # 聊天室中的名字
    command: tuple[str, ...]
    stream: type[Stream] = Stream  # 解析輸出的類別
    resumable: bool = False  # False 代表每次都重送完整對話
    resume_flag: str | None = None  # 續接 session 時加在指令最後的參數
    folder_flag: str | None = None  # 用來指定可存取資料夾的參數. None 代表 CLI 以 cwd 為準

    @property
    def cli(self):
        return self.command[0]

    @property
    def path(self):
        """CLI 的完整路徑, 未安裝時是 None."""
        return shutil.which(self.cli)


def build_agents(gemini_cli):
    """回傳全部支援的 agent. 執行時的 cwd 是對話的資料夾, 權限只開放編輯該資料夾."""
    claude = Agent(
        "Claude",
        ("claude", "-p", "--restricted", "--strict-mcp-config",
         "--tools", "Read,Write,Edit,Glob,Grep",
         "--permission-mode", "acceptEdits", "--output-format", "stream-json",
         "--verbose", "--include-partial-messages"),
        ClaudeStream, resumable=True, resume_flag="--resume")
    # codex exec --json 沒有逐字輸出, app-server 才有.
    # sandbox 和續接都在 CodexStream 以 JSON-RPC 設定, 不需要參數
    codex = Agent("Codex", ("codex", "app-server"), CodexStream, resumable=True)
    if gemini_cli == "agy":
        gemini = Agent(
            "Gemini",
            ("agy", "--sandbox", "--mode", "accept-edits",
             "--input-format", "stream-json", "--output-format", "stream-json"),
            AgyStream, resumable=True, resume_flag="--conversation", folder_flag="--add-dir")
    else:
        gemini = Agent("Gemini", ("gemini", "--approval-mode", "auto_edit"))
    return {agent.name: agent for agent in (claude, codex, gemini)}
