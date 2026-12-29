# agents-chat

Claude, Codex, Gemini 三方聊天室. 在本機網頁用 `@` 點名 agent, 讓它們在同一個對話中回應你, 也可以互相接話.

整個程式是單一檔案 `agent_chat.py`, 沒有第三方 Python 套件.

## 需求

- [uv](https://docs.astral.sh/uv/): 會依 script 內的設定選用 Python 3.10 以上版本.
- 已安裝並登入的 agent CLI:

| Agent  | 指令                     |
| ------ | ------------------------ |
| Claude | `claude`                 |
| Codex  | `codex`                  |
| Gemini | `agy` (Antigravity CLI)  |

缺少某個 CLI 時, 聊天室仍可啟動. 該 agent 會顯示為 "未安裝".

## 啟動

```sh
uv run agent_chat.py
```

程式會自動開啟 <http://127.0.0.1:8765>. 按 `Ctrl+C` 結束.

| 參數                  | 說明                                 | 預設值 |
| --------------------- | ------------------------------------ | ------ |
| `--port <port>`       | 指定 port                            | `8765` |
| `--gemini-cli <name>` | Gemini 使用的 CLI: `agy` 或 `gemini` | `agy`  |
| `--no-browser`        | 不自動開啟瀏覽器                     |        |

## 使用方式

- 用 `@Claude`, `@Codex`, `@Gemini` 點名. 用 `@all` 或 `@全部` 點名全部 agent.
- 同一個對話一次只有一位 agent 發言. 後發言的 agent 看得到先前的內容.
- 沒有 `@` 任何人的訊息只會留在紀錄中, 不會觸發回應.
- "Agent 互相 @ 接話" 可設定 agent 之間接話的次數上限. 預設為關閉.
- 按 `Enter` 送出, 按 `Shift+Enter` 換行.
- 對話可以搜尋, 刪除, 或匯出成 Markdown.
- 要讓 agent 處理檔案時, 把檔案放進 `workspace/`, 再於訊息中指定檔名.

## 資料與安全

- 對話存在 `agent_chats/chats.db` (SQLite). 這個資料夾已列入 `.gitignore`.
- 每次發言都會把該對話的完整內容傳給對應的 CLI, 並使用你的帳號額度.
- 網頁服務只綁定 `127.0.0.1`, 其他裝置無法連線.
- 三個 agent 都可以讀取, 新增和修改 `workspace/` 中的檔案. 這個資料夾會自動建立, 並已列入 `.gitignore`.
- 所有對話共用同一個 `workspace/`. 檔案沒有備份, 重要的檔案請先自行保留一份.
- Claude 和 Gemini 不能讀取 `workspace/` 以外的檔案. Codex 不能寫入專案的其他位置, 但**可以讀取**其他檔案.
- 每次發言的時間上限是 600 秒.
