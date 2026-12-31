# agents-chat

Claude, Codex, Antigravity 聊天室. 在 `agents.toml` 設定參與的 agent, 再到本機網頁用 `@` 點名. 它們會在同一個對話中同時或依序回應你, 也可以互相接話.

相依套件由 uv 自動安裝.

介紹網站: <https://seanmars.github.io/agents-chat/>

## 需求

- [uv](https://docs.astral.sh/uv/): 會依 `pyproject.toml` 的設定選用 Python 3.11 以上版本.
- [Node.js](https://nodejs.org/) 22.12 以上版本和 [pnpm](https://pnpm.io/): 用來 build 網頁.
- 已安裝並登入的 agent CLI:

| Provider      | 指令     |
| ------------- | -------- |
| `claude`      | `claude` |
| `codex`       | `codex`  |
| `antigravity` | `agy`    |

只需要安裝 `agents.toml` 用到的 CLI.

## 設定 agent

用選單建立或修改 `agents.toml`. 沒有 `agents.toml` 時無法啟動.

```sh
uv run setup
```

- 按鍵顯示在畫面下方. 按 `Ctrl+S` 儲存並離開.
- "CLI" 欄位顯示需要的指令是否已安裝.
- 儲存時會重寫整個檔案, 原本的註解不會保留.

也可以複製 `agents.example.toml` 為 `agents.toml`, 再直接修改. 每個 `[[agents]]` 是一個 agent. 數量不限, 同一個 provider 可以重複使用.

```toml
[[agents]]
provider = "claude"
model = "opus"
effort = "high"
name = "Reviewer"
```

| 參數       | 說明                                   | 預設值                              |
| ---------- | -------------------------------------- | ----------------------------------- |
| `provider` | `claude`, `codex` 或 `antigravity`     | 必填                                |
| `model`    | 請見下表                               | 必填                                |
| `effort`   | 請見下表                               | `medium`                            |
| `name`     | 聊天室中的名字. 只能使用文字, 數字, `_` 和 `-`, 不能重複 | provider 加上序號, 例如 `claude1` |

已知的 model 和 effort (2026-12-30 確認):

| Provider | Model | Effort |
| -------- | ----- | ------ |
| `claude` | `fable`, `opus`, `sonnet`, `haiku` (各系列的最新版本) | `low` `medium` `high` `xhigh` `max` |
| | `claude-fable-5-2`, `claude-fable-5-1`, `claude-fable-5`, `claude-opus-5-6`, `claude-opus-5-5`, `claude-opus-5`, `claude-opus-4-8`, `claude-opus-4-7`, `claude-sonnet-5-6`, `claude-sonnet-5-5`, `claude-sonnet-5`, `claude-haiku-5-5` | `low` `medium` `high` `xhigh` `max` |
| | `claude-opus-4-6`, `claude-sonnet-4-6` | `low` `medium` `high` `max` |
| `codex` | `gpt-6.3-astra` | `low` `medium` `high` `xhigh` `max` `ultra` `persistent` |
| | `gpt-6.2-astra`, `gpt-6.2-sol`, `gpt-6.1-terra`, `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol` | `low` `medium` `high` `xhigh` `max` `ultra` |
| | `gpt-6-luna`, `gpt-5.6-luna` | `low` `medium` `high` `xhigh` `max` |
| `antigravity` | `gemini-4-neon`, `gemini-helium`, `gemini-4-hydrogen` | `low` `medium` `high` `xhigh` |
| | `gemini-4-carbon`, `claude-opus-5-5`, `claude-sonnet-5-5` | `low` `medium` `high` |
| | `gemini-pro-orchestrator-neon`, `gemini-pro-orchestrator` | 不能設定 |

- 實際可用的 model 依你的帳號和 CLI 版本而不同. 用 `agy models` 或 Codex 的 `/model` 查詢.
- 使用不在表中的 model 時, 程式會顯示警告並直接交給 CLI. 清單在 `backend/agents_chat/agents/catalog.py`.

## 啟動

第一次啟動前, 以及更新程式碼後, 先 build 網頁:

```sh
uv run build
```

然後啟動:

```sh
uv run server
```

程式會自動開啟 <http://127.0.0.1:8765>. 按 `Ctrl+C` 結束. 修改 `agents.toml` 後, 請重新啟動.

| 參數                  | 說明                                 | 預設值 |
| --------------------- | ------------------------------------ | ------ |
| `--port <port>`       | 指定 port                            | `8765` |
| `--no-browser`        | 不自動開啟瀏覽器                     |        |
| `--dev-origin <url>`  | 允許 Vite 開發伺服器呼叫 API, 請見[開發](#開發) |  |

## 使用方式

- 用 `@` 加上 agent 的名字點名, 例如 `@claude1`. 不分大小寫. 用 `@all` 或 `@全部` 點名全部參與的 agent. 點名未參與的 agent 不會有回應.
- "點名多位時" 可選擇回應方式:
  - **同時回應** (預設): 被點名的 agent 同時開始, 發言內容會逐字顯示. 它們在下一回合才看得到彼此的發言.
  - **依序回應**: 一次一位. 後發言的 agent 看得到先前的內容. 適合辯論, 或請多位 agent 修改檔案.
- 沒有 `@` 任何人的訊息只會留在紀錄中, 不會觸發回應.
- "Agent 互相 @ 接話" 可設定 agent 之間接話的次數上限. 預設為關閉.
- 按 `Enter` 送出, 按 `Shift+Enter` 換行.
- agent 發言時不能送出訊息. 你可以先輸入文字, 等發言結束或按"停止"後再送出.
- 左側欄下方顯示每個 agent 的 provider, model, effort, 以及 CLI 是否未安裝.
- 對話可以搜尋, 刪除, 或匯出成 Markdown.
- 用右上角的按鈕切換淺色或深色 (Dracula) 主題. 瀏覽器會記住你的選擇. 選擇之前, 主題跟隨系統設定.
- 每個對話有自己的資料夾. 要讓 agent 處理檔案時:
  1. 按輸入框左下方的 `+`, 選擇檔案或圖片. 預覽會顯示在輸入框上方.
  2. 在訊息中點名 agent, 再送出. 附件這時才會存入資料夾, 並以 `@檔名` 加在訊息最後.
- 也可以按"複製資料夾路徑", 直接把檔案放進該資料夾. 新對話要先送出第一則訊息才有資料夾.
- 輸入 `@` 時, 選單也會列出資料夾中的檔案. 用上下鍵選擇, 按 `Tab` 或 `Enter` 補完. 檔名有空白, 或會被當成點名時, 會補完成 `@"檔名"`.
- 單一附件的上限是 50 MB. 同名的附件會加上序號, 不會覆蓋原有的檔案.

## 資料與安全

- 對話存在 `agent_chats/chats.db` (SQLite). 這個資料夾已列入 `.gitignore`.
- agent 第一次發言時會收到該對話的完整內容. 之後會續接同一個 session, 只收到新訊息. 每次發言都會使用你的帳號額度.
- Codex 透過 `codex app-server` 執行, 因為 `codex exec` 不支援逐字輸出.
- 停止, 發言失敗, 或找不到 session 時, 下一次發言會改用新的 session, 並重送完整內容. 同名的 agent 改用其他 provider 時也一樣.
- 傳給 agent 的每則訊息都會標示發言者. 發言中的假標記會失效, 以降低 agent 仿冒你或其他 agent 的風險.
- session 由各 CLI 保存在自己的資料夾. 在聊天室刪除對話時, **不會**刪除 CLI 保存的 session.
- 網頁服務只綁定 `127.0.0.1`, 其他裝置無法連線.
- 每個對話有一個唯一 ID (UUIDv7), 並使用 `workspace/<對話 ID>/` 當作資料夾. 同一個對話的 agent 共用這個資料夾, 都可以讀取, 新增和修改其中的檔案.
- 資料夾會自動建立, 並已列入 `.gitignore`. 檔案沒有備份, 重要的檔案請先自行保留一份.
- 刪除對話時, 只會移除空的資料夾. 有檔案的資料夾會保留, 請自行刪除.
- 從舊版升級時, 舊的對話會補上 ID 和資料夾. 直接放在 `workspace/` 中的舊檔案不會移動, 請自行搬到對話的資料夾.
- 同時回應時, 多位 agent 可能修改同一個檔案並互相覆蓋. 請改用依序回應, 或指定各自負責的檔案.
- Claude 和 Antigravity 不能讀取對話資料夾以外的檔案. Codex 不能寫入專案的其他位置, 但**可以讀取**其他檔案, 包括其他對話的資料夾.
- 每次發言的時間上限是 600 秒.

## 專案結構

| 路徑                           | 內容                                             |
| ------------------------------ | ------------------------------------------------ |
| `backend/agents_chat/cli.py`   | 指令列入口                                       |
| `backend/agents_chat/setup.py` | 建立 `agents.toml` 的 TUI (Textual)               |
| `backend/agents_chat/build.py` | build 網頁: 執行 `pnpm install` 和 `pnpm build` |
| `backend/agents_chat/server.py`| JSON API, 發言的 stream 與靜態檔案               |
| `backend/agents_chat/room.py`  | 聊天室狀態與發言排程                             |
| `backend/agents_chat/files.py` | 對話資料夾的檔案列表與附件                       |
| `backend/agents_chat/store.py` | SQLite 存取                                      |
| `backend/agents_chat/prompts.py` | 組合 prompt, 清理回覆                          |
| `backend/agents_chat/agents/`  | 讀寫 `agents.toml`, 各 CLI 的指令, 輸出解析與子行程管理 |
| `frontend/src/`                | 網頁 (Vite, Vue, AI SDK UI). build 結果在 `frontend/dist/`, 不放進 git |
| `site/`                        | 介紹網站. 直接用瀏覽器開啟 `site/index.html`, 不需要網路. 修改文字後執行 `uv run site/fonts/subset.py` 更新字型 |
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
