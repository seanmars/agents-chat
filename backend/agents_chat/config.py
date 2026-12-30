"""路徑與共用常數."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend" / "dist"  # uv run build 的結果
DATA_DIR = ROOT / "agent_chats"
WORKSPACE = ROOT / "workspace"  # agent 可讀寫的資料夾

USER = "使用者"
TIMEOUT = 600  # 每次發言的秒數上限
MAX_CHAIN = 20  # agent 互相接話的次數上限
