# agents-chat

Claude, Codex, Gemini 聊天室. 啟動時選擇參與的 agent, 再到本機網頁用 `@` 點名. 它們會在同一個對話中同時或依序回應你, 也可以互相接話.

相依套件由 uv 自動安裝.

## 需求

- [uv](https://docs.astral.sh/uv/): 會依 `pyproject.toml` 的設定選用 Python 3.10 以上版本.
- [Node.js](https://nodejs.org/) 22.12 以上版本和 [pnpm](https://pnpm.io/): 用來 build 網頁.
- 已安裝並登入的 agent CLI:

| Agent  | 指令                     |
| ------ | ------------------------ |
| Claude | `claude`                 |
| Codex  | `codex`                  |
| Gemini | `agy` (Antigravity CLI)  |

只需要安裝你想使用的 agent. 至少要有一個.

## 啟動

第一次啟動前, 以及更新程式碼後, 先 build 網頁:

```sh
uv run build
```

然後啟動:

```sh
uv run server
```

程式會顯示多選選單. 用上下鍵移動, 用空白鍵勾選, 按 `Enter` 確認. 預設會勾選全部已安裝的 agent.

選擇後, 程式會自動開啟 <http://127.0.0.1:8765>. 按 `Ctrl+C` 結束. 要更換 agent 時, 請重新啟動.

| 參數                  | 說明                                 | 預設值 |
| --------------------- | ------------------------------------ | ------ |
| `--agents <names>`    | 指定參與的 agent 並跳過詢問, 例如 `claude,codex,antigravity` | 詢問 |
| `--port <port>`       | 指定 port                            | `8765` |
| `--gemini-cli <name>` | Gemini 使用的 CLI: `agy` 或 `gemini` | `agy`  |
| `--no-browser`        | 不自動開啟瀏覽器                     |        |
| `--dev-origin <url>`  | 允許 Vite 開發伺服器呼叫 API, 請見[開發](#開發) |  |

## 使用方式

- 用 `@Claude`, `@Codex`, `@Gemini` 點名. 用 `@all` 或 `@全部` 點名全部參與的 agent. 點名未參與的 agent 不會有回應.
- "點名多位時" 可選擇回應方式:
  - **同時回應** (預設): 被點名的 agent 同時開始, 發言內容會逐字顯示. 它們在下一回合才看得到彼此的發言.
  - **依序回應**: 一次一位. 後發言的 agent 看得到先前的內容. 適合辯論, 或請多位 agent 修改檔案.
- 沒有 `@` 任何人的訊息只會留在紀錄中, 不會觸發回應.
- "Agent 互相 @ 接話" 可設定 agent 之間接話的次數上限. 預設為關閉.
- 按 `Enter` 送出, 按 `Shift+Enter` 換行.
- agent 發言時不能送出訊息. 你可以先輸入文字, 等發言結束或按"停止"後再送出.
- 對話可以搜尋, 刪除, 或匯出成 Markdown.
- 用右上角的按鈕切換淺色或深色 (Dracula) 主題. 瀏覽器會記住你的選擇. 選擇之前, 主題跟隨系統設定.
- 每個對話有自己的資料夾. 要讓 agent 處理檔案時:
  1. 送出第一則訊息以建立對話. 不要 `@` 任何人, agent 就不會先回應.
  2. 按"複製資料夾路徑", 把檔案放進該資料夾.
  3. 在訊息中點名 agent 並指定檔名.

## 資料與安全

- 對話存在 `agent_chats/chats.db` (SQLite). 這個資料夾已列入 `.gitignore`.
- agent 第一次發言時會收到該對話的完整內容. 之後會續接同一個 session, 只收到新訊息. 每次發言都會使用你的帳號額度.
- Codex 透過 `codex app-server` 執行, 因為 `codex exec` 不支援逐字輸出.
- 停止, 發言失敗, 或找不到 session 時, 下一次發言會改用新的 session, 並重送完整內容. `--gemini-cli gemini` 不支援續接, 每次都會重送.
- 傳給 agent 的每則訊息都會標示發言者. 發言中的假標記會失效, 以降低 agent 仿冒你或其他 agent 的風險.
- session 由各 CLI 保存在自己的資料夾. 在聊天室刪除對話時, **不會**刪除 CLI 保存的 session.
- 網頁服務只綁定 `127.0.0.1`, 其他裝置無法連線.
- 每個對話有一個唯一 ID (UUIDv7), 並使用 `workspace/<對話 ID>/` 當作資料夾. 同一個對話的 agent 共用這個資料夾, 都可以讀取, 新增和修改其中的檔案.
- 資料夾會自動建立, 並已列入 `.gitignore`. 檔案沒有備份, 重要的檔案請先自行保留一份.
- 刪除對話時, 只會移除空的資料夾. 有檔案的資料夾會保留, 請自行刪除.
- 從舊版升級時, 舊的對話會補上 ID 和資料夾. 直接放在 `workspace/` 中的舊檔案不會移動, 請自行搬到對話的資料夾.
- 同時回應時, 多位 agent 可能修改同一個檔案並互相覆蓋. 請改用依序回應, 或指定各自負責的檔案.
- Claude 和 Gemini 不能讀取對話資料夾以外的檔案. Codex 不能寫入專案的其他位置, 但**可以讀取**其他檔案, 包括其他對話的資料夾.
- 每次發言的時間上限是 600 秒.

## 專案結構

| 路徑                           | 內容                                             |
| ------------------------------ | ------------------------------------------------ |
| `backend/agents_chat/cli.py`   | 指令列入口, 選擇參與的 agent                     |
| `backend/agents_chat/build.py` | build 網頁: 執行 `pnpm install` 和 `pnpm build` |
| `backend/agents_chat/server.py`| JSON API, 發言的 stream 與靜態檔案               |
| `backend/agents_chat/room.py`  | 聊天室狀態與發言排程                             |
| `backend/agents_chat/store.py` | SQLite 存取                                      |
| `backend/agents_chat/prompts.py` | 組合 prompt, 清理回覆                          |
| `backend/agents_chat/agents/`  | 各 CLI 的指令, 輸出解析與子行程管理              |
| `frontend/src/`                | 網頁 (Vite, Vue, AI SDK UI). build 結果在 `frontend/dist/`, 不放進 git |
| `tests/`                       | 後端測試, 以及 `tests/ui/` 的網頁情境腳本        |

前後端只透過 `/api/*` 溝通. 發言以 AI SDK 的 UI message stream protocol 送出.

`ai` 和 `@ai-sdk/vue` 的版本是固定的. 請一起升級.

## 開發

用兩個終端機分別啟動後端和 Vite, 再開啟 <http://localhost:5173>:

```sh
uv run server --no-browser --dev-origin http://localhost:5173
pnpm --dir frontend dev
```

測試使用假的 agent CLI, 不會使用帳號額度:

```sh
uv run python -m unittest discover -s tests
```

網頁情境腳本需要 `playwright-cli`. 執行方式請見 `tests/ui/server.py`.
