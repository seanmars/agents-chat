"""路徑與共用常數."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "dist"  # uv run build 的結果
AGENTS_FILE = ROOT / "agents.toml"  # 參與聊天的 agent
DATA_DIR = ROOT / "agent_chats"
WORKSPACE = ROOT / "workspace"  # 每個對話在這裡有自己的子目錄, 名稱是對話的 UUID

USER = "使用者"
TIMEOUT = 600  # 每次發言的秒數上限
MAX_UPLOAD = 50 * 1024 * 1024  # 單一附件的大小上限. 要和 frontend/src/api.ts 相同
MAX_CHAIN = 20  # agent 互相接話的次數上限
