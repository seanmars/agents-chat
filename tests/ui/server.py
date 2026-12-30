"""啟動 UI 情境用的測試 server: 假 agent, 暫存資料庫, 固定的歷史對話.

用法: uv run build
      uv run python tests/ui/server.py [--port 8790]
然後: playwright-cli open http://127.0.0.1:8790/
      playwright-cli run-code --filename=tests/ui/scenario.js

情境會修改資料, 每次執行前都要重新啟動."""
import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import fake_agents  # noqa: E402

from agents_chat.room import Room  # noqa: E402
from agents_chat.server import Server  # noqa: E402
from agents_chat.store import open_store  # noqa: E402

RICH = """第一行 **粗體字** 和 `行內程式` 還有 @Codex
```js
const a = "<b>1</b>";
  縮排保留
```
<img src=x onerror="window.hacked = true"><b>不是標籤</b>"""


def seed(store):
    """情境腳本會用到的歷史對話. 最後一個是最近的對話."""
    def chat(title, *messages):
        chat_id = store.create(title, messages[-1][0])
        for when, who, text, kind in messages:
            store.add(chat_id, who, text, kind, when)

    chat("要刪除的對話", ("2026-01-01 08:00:00", "使用者", "請刪除我", "msg"))
    chat("採購/清單: 水果?",
         ("2026-01-02 09:10:11", "使用者", "@all 買什麼", "msg"),
         ("2026-01-02 09:10:21", "Codex", "買鳳梨", "msg"),
         ("2026-01-02 09:10:31", "Claude", "額度用完", "error"),
         ("2026-01-02 09:12:00", "使用者", "謝謝", "msg"))
    chat("格式範例",
         ("2026-01-03 10:00:00", "使用者", "@Claude 示範格式", "msg"),
         ("2026-01-03 10:00:05", "Claude", RICH, "msg"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--dev-origin")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        store = open_store(Path(temp) / "data")
        seed(store)
        room = Room(fake_agents(temp, missing=("Gemini",)), store, Path(temp) / "workspace")
        server = Server(room, args.port, args.dev_origin)
        print(f"http://127.0.0.1:{args.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            room.stop_all()
            store.db.close()


if __name__ == "__main__":
    main()
