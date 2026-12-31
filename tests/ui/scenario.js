// UI 行為的情境. 執行方式請見 tests/ui/server.py.
// 只用 role, label 和文字找元素, 不依賴 ID 和 class.
// 網址加上 ?only=list,history 時只執行指定的段落.
async (page) => {
  const start = new URL(page.url());
  const only = start.searchParams.get("only")?.split(",");
  const home = start.origin + "/";

  const main = page.getByRole("main");
  const nav = page.getByRole("navigation", { name: "對話列表" });
  const input = page.getByRole("textbox", { name: "訊息" });
  const find = page.getByRole("searchbox", { name: "搜尋對話" });
  const button = (name, exact = true) => page.getByRole("button", { name, exact });
  const seat = (name) => page.getByRole("button", { name: new RegExp("^@" + name) });
  const chat = (title) => nav.getByRole("button", { name: new RegExp("^" + title) });
  const option = (name) => menu.getByRole("option", { name: new RegExp("^@" + name) });
  const menu = page.getByRole("listbox"); // @ 選單. <select> 的 role 是 combobox
  const HINT = "沒有 @ 任何人時,訊息只會留在紀錄裡";

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  /** 等到 check 回傳 true. */
  async function until(message, check, timeout = 10000) {
    const end = Date.now() + timeout;
    for (;;) {
      if (await check()) return;
      if (Date.now() > end) throw new Error("沒有達成: " + message);
      await sleep(30);
    }
  }
  function same(message, actual, expected) {
    if (JSON.stringify(actual) !== JSON.stringify(expected))
      throw new Error(`${message}\n實際: ${JSON.stringify(actual)}\n預期: ${JSON.stringify(expected)}`);
  }
  const shown = (locator) => locator.waitFor({ timeout: 10000 });
  const hidden = (locator) => locator.waitFor({ state: "hidden", timeout: 10000 });
  const text = (value) => main.getByText(value, { exact: true });
  const top = async (locator) => (await locator.boundingBox()).y;
  const style = (locator, name) =>
    locator.evaluate((node, key) => getComputedStyle(node)[key], name);

  async function open(url = home) {
    // 只有 hash 不同時 goto 不會重新載入
    await page.goto("about:blank");
    await page.goto(url);
    await shown(seat("Claude"));
  }
  async function newChat() {
    await button("開新對話").click();
    await shown(main.getByText(HINT));
  }
  async function say(value) {
    await input.fill(value);
    await input.press("Enter");
  }
  const idle = () => until("發言結束", () => button("停止").isDisabled());

  const sections = {
    async list() {
      await open();
      await until("開啟最近的對話", () => /#\d+$/.test(page.url()));
      await shown(text("示範格式").or(main.getByText("示範格式")).first());
      const titles = await nav.getByRole("listitem").allInnerTexts();
      same("列表依更新時間排列", titles.map((t) => t.split("\n")[0].trim()),
        ["格式範例", "採購/清單: 水果?", "要刪除的對話"]);
      same("更新時間", /2026\/01\/03 10:00/.test(titles[0]), true);

      const before = page.url();
      await chat("採購").click();
      await shown(text("買鳳梨"));
      await hidden(main.getByText("示範格式"));
      same("切換後網址改變", page.url() !== before && /#\d+$/.test(page.url()), true);

      const selected = page.url();
      await open(selected);
      await shown(text("買鳳梨"));
      same("用網址開啟對話", page.url(), selected);

      await newChat();
      same("新對話沒有 hash", page.url(), home);
    },

    async agents() {
      await open();
      const details = page.getByRole("region", { name: "Agent 資訊" });
      const items = details.getByRole("listitem");
      same("顯示全部 agent 的設定", (await items.allInnerTexts()).map((t) => t.split(/\n+/)), [
        ["Claude", "claude", "opus", "effort high"],
        ["Codex", "codex", "gpt-6-sol", "effort low"],
        ["Gemini", "antigravity", "gemini-4-neon", "effort medium", "未安裝 CLI"],
      ]);
      same("使用 agent 的顏色", await style(details.getByText("Codex", { exact: true }), "color"),
        await style(seat("Codex"), "color"));
      const [list, box] = [await nav.boundingBox(), await details.boundingBox()];
      same("在對話列表下方", [box.x, box.y], [list.x, list.y + list.height]);
      same("貼齊底部", box.y + box.height, page.viewportSize().height);
    },

    async search() {
      await open();
      await find.fill("鳳梨");
      await shown(nav.getByText("Codex:買鳳梨"));
      same("只列出符合的對話", await nav.getByRole("listitem").count(), 1);
      await find.fill("謝謝");
      await shown(nav.getByText("你:謝謝"));
      await find.fill("100%不存在");
      await shown(nav.getByText("找不到符合的對話"));
      await find.fill("");
      await until("還原列表", async () => (await nav.getByRole("listitem").count()) >= 3);
    },

    async delete() {
      await open();
      const row = nav.getByRole("listitem").filter({ hasText: "要刪除的對話" });
      await row.hover();
      await row.getByRole("button", { name: "刪除", exact: true }).click();
      await shown(row.getByRole("button", { name: "確定刪除" }));
      await main.click();
      await hidden(row.getByRole("button", { name: "確定刪除" }));
      same("取消後還在", await row.count(), 1);

      await chat("要刪除的對話").click();
      await shown(text("請刪除我"));
      await row.getByRole("button", { name: "刪除", exact: true }).click();
      await row.getByRole("button", { name: "確定刪除" }).click();
      await until("從列表消失", async () => (await row.count()) === 0);
      await shown(main.getByText(HINT));
      same("刪除目前的對話後回到新對話", page.url(), home);
      await open();
      same("重新整理後仍不存在", await row.count(), 0);
    },

    async narrow() {
      await page.setViewportSize({ width: 500, height: 800 });
      try {
        await open();
        await hidden(nav);
        await button("對話列表").click();
        await shown(nav);
        await chat("採購").click();
        await shown(text("買鳳梨"));
        await hidden(nav);
        await button("對話列表").click();
        await shown(nav);
        await page.mouse.click(480, 400);
        await hidden(nav);
      } finally {
        await page.setViewportSize({ width: 1280, height: 720 });
      }
      await shown(nav);
      await hidden(button("對話列表"));
    },

    async narrowDelete() {
      await open();
      await newChat();
      await say("窄螢幕刪除");
      await until("網址變成對話 ID", () => /#\d+$/.test(page.url()));
      const row = nav.getByRole("listitem").filter({ hasText: "窄螢幕刪除" });
      await shown(row);
      await page.setViewportSize({ width: 500, height: 800 });
      try {
        await button("對話列表").click();
        await row.getByRole("button", { name: "刪除", exact: true }).click();
        await row.getByRole("button", { name: "確定刪除" }).click();
        await shown(main.getByText(HINT));
        await hidden(nav);
        await until("聚焦輸入框", () => input.evaluate((node) => node === document.activeElement));
      } finally {
        await page.setViewportSize({ width: 1280, height: 720 });
      }
    },

    async history() {
      await open();
      await chat("格式範例").click();
      const bold = text("粗體字");
      await shown(bold);
      same("粗體", Number(await style(bold, "fontWeight")) >= 700, true);
      same("行內 code", /Consolas/.test(await style(text("行內程式"), "fontFamily")), true);
      same("@ 使用 agent 的顏色", await style(text("@Codex"), "color"),
        await style(seat("Codex"), "color"));
      const block = main.getByText("縮排保留");
      same("code block", [await block.textContent(), await style(block, "whiteSpace")],
        ['const a = "<b>1</b>";\n  縮排保留', "pre"]);
      await shown(main.getByText('<img src=x onerror="window.hacked = true"><b>不是標籤</b>'));
      same("HTML 沒有執行", await page.evaluate(() => window.hacked === undefined), true);
      same("沒有產生圖片", await main.getByRole("img").count(), 0);

      await chat("採購").click();
      await shown(main.getByText("發言失敗:額度用完"));
      await shown(main.getByText("01/02 09:10").first());
      await shown(main.getByText("你", { exact: false }).first());
      const rows = ["@all 買什麼", "買鳳梨", "發言失敗:額度用完", "謝謝"];
      const tops = [];
      for (const row of rows) tops.push(await top(main.getByText(row).last()));
      same("依時間排列", tops, [...tops].sort((a, b) => a - b));
    },

    async dark() {
      const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      await page.emulateMedia({ colorScheme: "light" });
      await open();
      same("淺色", await background(), "rgb(247, 247, 251)");
      await page.emulateMedia({ colorScheme: "dark" });
      same("深色", await background(), "rgb(40, 42, 54)");
      await page.emulateMedia({ colorScheme: "light" });
    },

    async theme() {
      const background = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
      const [light, dracula] = ["rgb(247, 247, 251)", "rgb(40, 42, 54)"];
      await page.emulateMedia({ colorScheme: "light" });
      await open();
      try {
        await button("切換為深色主題").click();
        same("切換為深色", await background(), dracula);
        await open();
        same("重新整理後保留深色", await background(), dracula);

        await page.emulateMedia({ colorScheme: "dark" });
        await button("切換為淺色主題").click();
        same("切換為淺色", await background(), light);
        await open();
        same("選擇優先於系統設定", await background(), light);
        await shown(button("切換為深色主題"));
      } finally {
        await page.evaluate(() => localStorage.removeItem("theme"));
        await page.emulateMedia({ colorScheme: "light" });
      }
    },

    async export() {
      await open();
      await chat("採購").click();
      await shown(text("買鳳梨"));
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        button("匯出 Markdown").click(),
      ]);
      same("檔名", download.suggestedFilename(), "採購 清單  水果.md");
      const chunks = [];
      for await (const chunk of await download.createReadStream()) chunks.push(chunk);
      same("內容", Buffer.concat(chunks).toString("utf8"),
        "# 採購/清單: 水果?\n\n" +
        "## 使用者 (2026-01-02 09:10)\n\n@all 買什麼\n\n" +
        "## Codex (2026-01-02 09:10)\n\n買鳳梨\n\n" +
        "## Claude (2026-01-02 09:10)\n\n額度用完\n\n" +
        "## 使用者 (2026-01-02 09:12)\n\n謝謝\n");
      await newChat();
      same("沒有訊息時不能匯出", await button("匯出 Markdown").isDisabled(), true);
    },

    async folder() {
      await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
      const copy = async () => {
        await button("複製資料夾路徑").click();
        await shown(button("已複製路徑"));
        return page.evaluate(() => navigator.clipboard.readText());
      };
      await open();
      const latest = await copy();
      same("以 UUIDv7 命名", /[\\/]workspace[\\/][\da-f]{8}-[\da-f]{4}-7[\da-f]{3}-[89ab][\da-f]{3}-[\da-f]{12}$/.test(latest), true);
      await chat("採購").click();
      await shown(text("買鳳梨"));
      same("每個對話不同", (await copy()) !== latest, true);
      await newChat();
      same("新對話沒有資料夾", await button("複製資料夾路徑").isDisabled(), true);
    },

    async exportBusy() {
      await open();
      await newChat();
      await say("@Claude @Codex 發言中匯出 [[Claude/hang: 說到一半]] [[Codex: 已經說完]]");
      await shown(text("說到一半"));
      await shown(text("已經說完"));
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        button("匯出 Markdown").click(),
      ]);
      const chunks = [];
      for await (const chunk of await download.createReadStream()) chunks.push(chunk);
      const headings = Buffer.concat(chunks).toString("utf8").match(/^## .*$/gm);
      same("只匯出完成的發言", headings.map((h) => h.replace(/\(\d{4}-\d\d-\d\d \d\d:\d\d\)$/, "(時間)")),
        ["## 使用者 (時間)", "## Codex (時間)"]);
      await button("停止").click();
      await idle();
    },

    async menu() {
      await open();
      await newChat();
      same("未安裝", /未安裝/.test(await seat("Gemini").textContent()), true);

      await input.pressSequentially("嗨 @c");
      await shown(option("Claude"));
      same("選項", await menu.getByRole("option").allTextContents(), ["@Claude", "@Codex"]);
      const picked = () => menu.getByRole("option", { selected: true }).textContent();
      same("預設選第一個", await picked(), "@Claude");
      await input.press("ArrowDown");
      await until("往下移動", async () => (await picked()) === "@Codex");
      await input.press("ArrowDown");
      await until("循環到第一個", async () => (await picked()) === "@Claude");
      await input.press("ArrowUp");
      await until("往上移動", async () => (await picked()) === "@Codex");
      await input.press("Enter");
      same("Enter 選擇", await input.inputValue(), "嗨 @Codex ");
      await hidden(option("Codex"));

      await input.pressSequentially("@a");
      await shown(option("all"));
      await input.press("Tab");
      same("Tab 選擇", await input.inputValue(), "嗨 @Codex @all ");

      await input.pressSequentially("@g");
      await shown(option("Gemini"));
      await input.press("Escape");
      await hidden(option("Gemini"));
      same("Escape 保留文字", await input.inputValue(), "嗨 @Codex @all @g");

      await input.fill("@cl");
      await shown(option("Claude"));
      await option("Claude").click();
      same("點擊選項", await input.inputValue(), "@Claude ");
      await seat("Codex").click();
      same("點擊 agent", await input.inputValue(), "@Claude @Codex ");

      // 輸入法選字時的 Enter
      await input.evaluate((node) => node.dispatchEvent(new KeyboardEvent("keydown",
        { key: "Enter", isComposing: true, bubbles: true, cancelable: true })));
      await sleep(300);
      same("選字時不送出", await input.inputValue(), "@Claude @Codex ");
      await shown(main.getByText(HINT));

      await input.fill("第一行");
      await input.press("Shift+Enter");
      await input.pressSequentially("第二行");
      same("Shift+Enter 換行", await input.inputValue(), "第一行\n第二行");
      await input.fill("");
    },

    async attach() {
      const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==";
      const image = { name: "圖 片.png", mimeType: "image/png", buffer: Buffer.from(PNG, "base64") };
      const file = (name) => ({ name, mimeType: "text/plain", buffer: Buffer.from("內容") });
      const previews = page.getByRole("list", { name: "附件" });
      const chooser = page.locator('input[type="file"]');
      const choose = (files) => chooser.setInputFiles(files);
      await open();
      await newChat();
      // playwright-cli 會攔截檔案選擇視窗, 所以只確認按鈕會開啟它
      await chooser.evaluate((node) => node.addEventListener("click", (event) => {
        event.preventDefault();
        window.chooserOpened = true;
      }, { once: true }));
      await button("加入檔案或圖片").click();
      same("+ 開啟檔案選擇視窗", await page.evaluate(() => window.chooserOpened), true);
      await choose([image, file("CLAUDE.md"), file("移除.txt")]);
      const preview = previews.getByRole("img", { name: "圖 片.png" });
      await until("圖片預覽", () => preview.evaluate((node) => node.naturalWidth === 1));
      await shown(previews.getByText("CLAUDE.md"));
      same("預覽在輸入框上方", (await top(previews)) < (await top(input)), true);
      await button("移除 移除.txt").click();
      same("移除附件", await previews.getByRole("listitem").count(), 2);

      await page.route("**/files?*", (route) => route.abort());
      await say("看附件");
      await shown(page.getByRole("alert"));
      same("失敗時還原", [await input.inputValue(), await previews.getByRole("listitem").count()], ["看附件", 2]);
      await page.unroute("**/files?*");
      await until("可以送出", () => button("送出").isEnabled());
      await input.press("Enter");
      await shown(main.getByText('@"圖 片.png" @"CLAUDE.md"'));
      await hidden(previews);
      await hidden(page.getByRole("alert"));
      same("檔名不會點名 agent", await main.getByText("Claude 收到").count(), 0);

      await until("可以送出", () => button("送出").isEnabled());
      await choose([file("notes.md")]);
      await button("送出").click();
      await shown(text("@notes.md"));

      await until("可以送出", () => button("送出").isEnabled());
      await input.pressSequentially("看 @");
      await shown(option("notes.md"));
      same("agent 在檔案之前", await menu.getByRole("option").allTextContents(),
        ["@Claude", "@Codex", "@Gemini", "@all(全部)", "@CLAUDE.md", "@notes.md", "@圖 片.png"]);
      await input.pressSequentially("OTE");
      await until("只留下符合的檔案", async () => (await menu.getByRole("option").count()) === 1);
      await input.press("Tab");
      same("Tab 補完檔案", await input.inputValue(), "看 @notes.md ");
      await input.pressSequentially("@cl");
      await shown(option("CLAUDE.md"));
      await input.press("ArrowDown");
      await input.press("Enter");
      same("會誤認成點名的檔名加上引號", await input.inputValue(), '看 @notes.md @"CLAUDE.md" ');
      await input.pressSequentially("@圖");
      await option("圖 片").click();
      same("有空白的檔名加上引號", await input.inputValue(), '看 @notes.md @"CLAUDE.md" @"圖 片.png" ');
      await input.fill("");
    },

    async choices() {
      await open();
      const mode = page.getByRole("combobox", { name: "點名多位時" });
      const chain = page.getByRole("combobox", { name: "接話" });
      same("預設值", [await mode.inputValue(), await chain.inputValue()], ["parallel", "0"]);
      await mode.selectOption("依序回應");
      await chain.selectOption("最多 8 次");
      await open();
      same("重新整理後保留", [await mode.inputValue(), await chain.inputValue()], ["serial", "8"]);
      await mode.selectOption("同時回應");
      await chain.selectOption("關閉");
    },

    async send() {
      await open();
      await newChat();
      await say("只是紀錄");
      await shown(text("只是紀錄"));
      await until("網址變成對話 ID", () => /#\d+$/.test(page.url()));
      same("輸入框清空", await input.inputValue(), "");
      await shown(chat("只是紀錄"));
      await hidden(main.getByText(HINT));
      same("沒有點名時不能停止", await button("停止").isDisabled(), true);

      await input.fill("按鈕送出");
      await button("送出").click();
      await shown(text("按鈕送出"));
    },

    async stream() {
      await open();
      await newChat();
      const long = "一二三四五六七八九十甲乙丙丁戊己庚辛壬癸";
      await say(`@Claude @Codex 開始 [[Claude/slow: ${long}]] [[Codex: 乙先說完]]`);
      await shown(main.getByText("思考中…").first());
      await until("Claude 思考中", async () => /思考中/.test(await seat("Claude").textContent()));
      await until("列表顯示回應中", async () => /回應中…/.test(await nav.innerText()));
      await shown(text("乙先說完"));
      const partial = main.getByText(/^一二三四/);
      await shown(partial);
      same("逐字顯示", (await partial.textContent()).length < long.length, true);
      // 文字先出現, 狀態變成完成後才會移到上方. 移動時會重建元素, 這時沒有座標
      await until("完成的排在發言中的上方", async () => {
        const [done, speaking] = [await text("乙先說完").boundingBox(), await partial.boundingBox()];
        return done !== null && speaking !== null && done.y < speaking.y;
      });
      same("這時 Claude 還在發言中", (await partial.textContent()).length < long.length, true);
      same("可以停止", await button("停止").isDisabled(), false);

      const url = page.url();
      await open(url); // 重新整理後接續顯示
      await shown(partial);
      await shown(text(long));
      await idle();
      same("完成後順序不變", (await top(text("乙先說完"))) < (await top(text(long))), true);
      same("狀態清除", await seat("Claude").textContent(), "@Claude");
      await until("列表不再顯示回應中", async () => !/回應中…/.test(await nav.innerText()));
    },

    async serial() {
      await open();
      await newChat();
      await page.getByRole("combobox", { name: "點名多位時" }).selectOption("依序回應");
      await page.getByRole("combobox", { name: "接話" }).selectOption("最多 4 次");
      await say("@Claude @Codex 依序 [[Claude/slow: 甲慢慢說完這一句話]] [[Codex: 請(at)Claude 補充]]");
      await until("Codex 排隊中", async () => /排隊中/.test(await seat("Codex").textContent()));
      await shown(main.getByText("補充", { exact: false }).last());
      await until("接話", async () => (await text("甲慢慢說完這一句話").count()) === 2, 20000);
      await idle();
      await page.getByRole("combobox", { name: "點名多位時" }).selectOption("同時回應");
      await page.getByRole("combobox", { name: "接話" }).selectOption("關閉");
    },

    async error() {
      await open();
      await newChat();
      await say("@Claude @Codex 測試失敗 [[Claude/fail: 壞掉了]] [[Codex: 我沒事]]");
      await shown(main.getByText(/^發言失敗:[\s\S]*壞掉了/));
      await shown(text("我沒事"));
      await idle();
    },

    async stop() {
      await open();
      await newChat();
      await say("@Claude @Codex 測試停止 [[Claude/hang: 說到一半]] [[Codex: 已經說完]]");
      await shown(text("說到一半"));
      await shown(text("已經說完"));
      await button("停止").click();
      await hidden(text("說到一半"));
      await idle();
      await shown(text("已經說完"));
      same("狀態清除", await seat("Claude").textContent(), "@Claude");
      await open(page.url());
      await shown(text("已經說完"));
      same("重新整理後仍不存在", await text("說到一半").count(), 0);
    },

    async busy() {
      await open();
      await newChat();
      await say("@Claude 測試發言中 [[Claude/slow: 一二三四五六七八九十甲乙]]");
      await until("Claude 思考中", async () => /思考中/.test(await seat("Claude").textContent()));
      await input.fill("插話");
      await input.press("Enter");
      same("發言中不能按送出", await button("送出").isDisabled(), true);
      await sleep(300);
      same("發言中按 Enter 保留文字", await input.inputValue(), "插話");
      same("發言中沒有送出", await text("插話").count(), 0);
      await idle();
      await until("可以送出", () => button("送出").isEnabled());
      await input.press("Enter");
      await shown(text("插話"));
    },

    async switch() {
      await open();
      await newChat();
      await say("@Claude 測試切換 [[Claude/slow: 甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳]]");
      const partial = main.getByText(/^甲乙丙丁/);
      await shown(partial);
      await chat("採購").click();
      await shown(text("買鳳梨"));
      await sleep(600);
      same("不顯示前一個對話的內容", await partial.count(), 0);
      same("狀態屬於目前的對話", await seat("Claude").textContent(), "@Claude");
      await chat("測試切換").click();
      await shown(partial);
      await shown(text("甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳"));
      await hidden(text("買鳳梨"));
    },

    async tabs() {
      await open();
      await newChat();
      await say("同步分頁");
      await until("網址變成對話 ID", () => /#\d+$/.test(page.url()));
      const other = await page.context().newPage();
      try {
        const there = (value) => other.getByRole("main").getByText(value);
        await other.goto(page.url());
        await shown(there("同步分頁"));
        await say(`@Claude 第二則 [[Claude/slow: ${"一二三四五六七八".repeat(8)}寅卯]]`);
        await shown(there(/^一二三四/));
        const size = (await there(/^一二三四/).textContent()).length;
        same("另一個分頁逐字顯示", size < 66, true);
        await shown(there(/寅卯$/));
        await idle();
        await until("可以送出", () => button("送出").isEnabled());
        await say("沒有點名的訊息");
        await shown(there("沒有點名的訊息"));

        const row = nav.getByRole("listitem").filter({ hasText: "同步分頁" });
        await row.getByRole("button", { name: "刪除", exact: true }).click();
        await row.getByRole("button", { name: "確定刪除" }).click();
        await shown(there(HINT));
      } finally {
        await other.close();
      }
    },

    async gap() {
      // 載入歷史之後, 接上 stream 之前就完成的發言
      await open();
      await newChat();
      await say("@Claude 測試空窗 [[Claude/slow: 一二三四五六七八]]");
      await shown(main.getByText(/^一二三四/));
      await page.route("**/stream", async (route) => {
        await sleep(2000);
        await route.continue().catch(() => {});
      });
      await open(page.url());
      await shown(text("一二三四五六七八"));
      await page.unroute("**/stream");
      await idle();
    },

    async scroll() {
      await open();
      await newChat();
      const lines = Array.from({ length: 60 }, (_, i) => "第" + i + "行").join("\n");
      const gap = () => main.evaluate((n) => n.scrollHeight - n.scrollTop - n.clientHeight);
      await say(`@Claude 捲動 [[Claude/slow: ${lines}]]`);
      const reply = main.getByText(/^第0行/);
      // 使用者的訊息本身就超過一頁, 所以要等回覆也變長
      await until("回覆變長", async () => (await reply.count()) &&
        (await reply.textContent()).split("\n").length > 12, 30000);
      await until("維持在底部", async () => (await gap()) < 80, 500);
      await main.evaluate((n) => (n.scrollTop = 0));
      const size = (await reply.textContent()).length;
      await until("內容增加", async () => (await reply.textContent()).length > size);
      same("不在底部時不捲動", await main.evaluate((n) => n.scrollTop), 0);
      await button("停止").click();
      await idle();
    },

    async offline() {
      await open();
      await newChat();
      const banner = page.getByRole("status").filter({ hasText: "與程式的連線中斷" });
      await hidden(banner);
      await page.route("**/api/**", (route) => route.abort());
      await say("這則會失敗");
      await shown(banner);
      await until("還原文字", async () => (await input.inputValue()) === "這則會失敗");
      await page.unroute("**/api/**");
      await input.press("Enter");
      await shown(text("這則會失敗"));
      await hidden(banner);
      same("只送出一次", await text("這則會失敗").count(), 1);
    },
  };

  const names = only ?? Object.keys(sections);
  for (const name of names) {
    if (!sections[name]) throw new Error("沒有這個段落: " + name);
    try {
      await sections[name]();
    } catch (error) {
      throw new Error(`[${name}] ${error.message}`);
    }
  }
  return "通過: " + names.join(", ");
}
