"""指令列入口: 解析參數, 讀取 agents.toml, 啟動 server."""
import argparse
import sys
import webbrowser

from .agents import SettingsError, load_agents
from .config import AGENTS_FILE, DATA_DIR, FRONTEND, WORKSPACE
from .room import Room
from .server import Server
from .store import open_store


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--dev-origin", metavar="URL",
                        help="允許 Vite 開發伺服器的頁面呼叫 API, 例如 http://localhost:5173")
    return parser.parse_args()


def read_agents():
    """讀取參與的 agent. 設定錯誤或 CLI 未安裝時結束程式."""
    try:
        agents, warnings = load_agents(AGENTS_FILE)
    except SettingsError as err:
        sys.exit(str(err))
    missing = dict.fromkeys(agent.cli for agent in agents if not agent.path)
    if missing:
        sys.exit(f"找不到指令:{', '.join(missing)}。請確認已安裝,並重開終端機再啟動")
    for warning in warnings:
        print(f"警告:{warning}", file=sys.stderr)
    return agents


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    if not (FRONTEND / "index.html").is_file():
        sys.exit("找不到網頁檔案。請先在專案根目錄執行:uv run build")

    agents = read_agents()
    room = Room(agents, open_store(DATA_DIR), WORKSPACE)
    try:
        server = Server(room, args.port, args.dev_origin)
    except OSError:
        sys.exit(f"port {args.port} 已被使用,請改用 --port 8766")
    url = f"http://127.0.0.1:{args.port}"
    print(f"聊天室已啟動:{url}\n參與的 agent:")
    for agent in agents:
        print(f"  @{agent.name}  {agent.provider} / {agent.model} / {agent.effort or '不設定 effort'}")
    print("按 Ctrl+C 結束")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        room.stop_all()
