"""指令列入口: 解析參數, 選擇參與的 agent, 啟動 server."""
import argparse
import re
import sys
import webbrowser

import questionary

from .agents import NAMES, build_agents
from .config import DATA_DIR, FRONTEND
from .room import Room
from .server import Server
from .store import open_store

# --agents 可用的名稱 -> 聊天室中的名字
AGENT_KEYS = {"claude": "Claude", "codex": "Codex",
              "antigravity": "Gemini", "gemini": "Gemini"}


def parse_agents(text):
    """把 --agents 的值轉成 agent 名稱."""
    keys = [k for k in re.split(r"[,\s]+", text.lower()) if k]
    if not keys or any(k not in AGENT_KEYS for k in keys):
        raise argparse.ArgumentTypeError(
            f"可用的 agent 是 claude, codex, antigravity,收到 {text!r}")
    picked = {AGENT_KEYS[k] for k in keys}
    return [n for n in NAMES if n in picked]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--gemini-cli", default="agy", choices=["agy", "gemini"])
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--agents", type=parse_agents, metavar="NAME,...",
                        help="參與的 agent: claude, codex, antigravity。省略時會詢問")
    parser.add_argument("--dev-origin", metavar="URL",
                        help="允許 Vite 開發伺服器的頁面呼叫 API, 例如 http://localhost:5173")
    return parser.parse_args()


def ask_agents(agents, ready):
    """用多選選單詢問. 預設勾選全部已安裝的 agent, 未安裝的不能勾選."""
    choices = [questionary.Choice(
        "Antigravity (@Gemini)" if agent.cli == "agy" else name, value=name,
        checked=name in ready, disabled=None if name in ready else "未安裝")
        for name, agent in agents.items()]
    return questionary.checkbox(
        "選擇參與的 agent", choices=choices,
        instruction="(上下鍵移動,空白鍵勾選,a 全選,Enter 確認)",
        validate=lambda picked: bool(picked) or "請至少選擇一個 agent").unsafe_ask()


def select_agents(chosen, agents):
    """決定參與的 agent 名稱: --agents 優先, 其次詢問使用者."""
    ready = [name for name, agent in agents.items() if agent.path]
    if chosen:
        missing = [agents[n].cli for n in chosen if n not in ready]
        if missing:
            sys.exit(f"找不到指令:{', '.join(missing)}。請確認已安裝,並重開終端機再啟動")
        return chosen
    if not ready:
        sys.exit("找不到任何 agent CLI。請先安裝 claude、codex 或 agy")
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return ready
    try:
        return ask_agents(agents, ready)
    except EOFError:  # Windows 的 NUL 也會被當成 tty
        return ready
    except KeyboardInterrupt:
        sys.exit("\n已取消")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    if not (FRONTEND / "index.html").is_file():
        sys.exit("找不到網頁檔案。請先在專案根目錄執行:\n"
                 "  pnpm --dir frontend install\n  pnpm --dir frontend build")

    agents = build_agents(args.gemini_cli)
    names = select_agents(args.agents, agents)
    room = Room([agents[n] for n in names], open_store(DATA_DIR))
    try:
        server = Server(room, args.port, args.dev_origin)
    except OSError:
        sys.exit(f"port {args.port} 已被使用,請改用 --port 8766")
    url = f"http://127.0.0.1:{args.port}"
    print(f"聊天室已啟動:{url}\n參與的 agent:{', '.join(names)}\n按 Ctrl+C 結束")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        room.stop_all()
