"""指令列入口: 用 TUI 建立或修改 agents.toml."""
import sys

from rich.text import Text
from textual import on
from textual.app import App
from textual.containers import Horizontal, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Select, Static

from .agents import SettingsError, parse_agents, read_items, write_items
from .agents.catalog import DEFAULT_EFFORT, MODELS
from .config import AGENTS_FILE

OTHER = ""  # model 選單中"其他"的值
NO_EFFORT = ""  # model 不能設定 effort 時, effort 選單的值


def _model_options(provider):
    return [*((model, model) for model in MODELS[provider]), ("其他 (自行輸入)", OTHER)]


def _effort_options(provider, model, current=None):
    """model 是 OTHER 時, 列出該 provider 的全部 effort 和目前的值."""
    efforts = MODELS[provider].get(model)
    if efforts is None:
        known = [effort for values in MODELS[provider].values() for effort in values]
        efforts = dict.fromkeys([*known, *([current] if current else [])])
    if not efforts:
        return [("這個 model 不能設定", NO_EFFORT)]
    return [(f"{effort} (預設)" if effort == DEFAULT_EFFORT else effort, effort)
            for effort in efforts]


class AgentForm(ModalScreen):
    """新增或修改一個 agent. 結果是 [[agents]] 的內容, 取消時是 None."""

    BINDINGS = [("escape", "dismiss", "取消")]

    def __init__(self, title, item, check):
        """check(item) 在內容不正確時丟出 SettingsError."""
        super().__init__()
        self.heading, self.item, self.check = title, item, check
        self.provider = item.get("provider", next(iter(MODELS)))
        model = item.get("model", next(iter(MODELS[self.provider])))
        self.model = model if model in MODELS[self.provider] else OTHER

    def compose(self):
        efforts = _effort_options(self.provider, self.model, self.item.get("effort"))
        effort = self.item.get("effort", DEFAULT_EFFORT)
        with VerticalScroll(classes="dialog", can_focus=False):
            yield Label(self.heading, classes="heading")
            yield Label("Provider")
            yield Select([(p, p) for p in MODELS], value=self.provider, allow_blank=False,
                         id="provider")
            yield Label("Model")
            yield Select(_model_options(self.provider), value=self.model, allow_blank=False,
                         id="model")
            other = Input(self.item.get("model", "") if self.model == OTHER else "",
                          placeholder="model 名稱, 會直接交給 CLI", id="other")
            other.display = self.model == OTHER
            yield other
            yield Label("Effort")
            yield Select(efforts, value=effort if len(efforts) > 1 else NO_EFFORT,
                         allow_blank=False, disabled=len(efforts) == 1, id="effort")
            yield Label("名字")
            yield Input(self.item.get("name", ""), id="name",
                        placeholder="留空時使用 provider 加上序號, 例如 claude1")
            yield Static(id="error", markup=False)
            with Horizontal(classes="buttons"):
                yield Button("確定", variant="primary", id="ok")
                yield Button("取消", id="cancel")

    @on(Select.Changed, "#provider")
    def provider_changed(self, event):
        if event.value == self.provider:  # 選單顯示初始值時也會送出 Changed
            return
        self.provider = event.value
        self.model = next(iter(MODELS[self.provider]))
        menu = self.query_one("#model", Select)
        menu.set_options(_model_options(self.provider))
        menu.value = self.model
        self.update_model()

    @on(Select.Changed, "#model")
    def model_changed(self, event):
        # 換 provider 後, 舊選項的 Changed 可能較晚送達. 以選單目前的值為準
        value = event.select.value
        if value != self.model:
            self.model = value
            self.update_model()

    def update_model(self):
        """依目前的 model 更新其他欄位. effort 仍然可用時保留."""
        self.query_one("#other").display = self.model == OTHER
        menu = self.query_one("#effort", Select)
        options, current = _effort_options(self.provider, self.model), menu.value
        values = [value for _, value in options]
        menu.set_options(options)
        menu.value = next(v for v in (current, DEFAULT_EFFORT, NO_EFFORT) if v in values)
        menu.disabled = values == [NO_EFFORT]

    @on(Input.Submitted)
    @on(Button.Pressed, "#ok")
    def submit(self):
        item = {"provider": self.provider,
                "model": self.model or self.query_one("#other", Input).value.strip(),
                "effort": self.query_one("#effort", Select).value,
                "name": self.query_one("#name", Input).value.strip()}
        item = {key: value for key, value in item.items() if value or key == "model"}
        try:
            self.check(item)
        except SettingsError as err:
            error = self.query_one("#error", Static)
            error.update(str(err))
            self.call_after_refresh(error.scroll_visible)  # 終端機較矮時可能在畫面外
        else:
            self.dismiss(item)

    @on(Button.Pressed, "#cancel")
    def cancel(self):
        self.dismiss()


class ConfirmQuit(ModalScreen):
    """結果是 True 時放棄修改."""

    BINDINGS = [("escape", "dismiss", "取消")]

    def compose(self):
        with VerticalScroll(classes="dialog", can_focus=False):
            yield Label("還有未儲存的修改. 要放棄並離開嗎?", classes="heading")
            with Horizontal(classes="buttons"):
                yield Button("繼續編輯", variant="primary", id="stay")
                yield Button("放棄並離開", variant="error", id="leave")

    @on(Button.Pressed)
    def choose(self, event):
        self.dismiss(event.button.id == "leave")


class SetupApp(App):
    """編輯 agent 清單. 儲存後的 return value 是已寫入的 agent, 沒有儲存時是 None.

    items 隨時都能通過 parse_agents 的檢查, 或是空的."""

    TITLE = "設定 agents.toml"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [("a", "add", "新增"), ("e", "edit", "編輯"), ("d", "delete", "刪除"),
                ("shift+up", "move(-1)", "上移"), ("shift+down", "move(1)", "下移"),
                ("ctrl+s", "save", "儲存並離開"), ("q", "quit", "離開")]
    CSS = """
    #empty { padding: 1 2; }
    DataTable { height: 1fr; }
    ModalScreen { align: center middle; }
    .dialog { width: 64; max-width: 100%; height: auto; max-height: 100%;
              padding: 0 2; border: round $primary; background: $surface; }
    .heading { text-style: bold; }
    .buttons { height: auto; align-horizontal: right; }
    .buttons Button { margin-left: 2; }
    #error { color: $text-error; }
    """

    def __init__(self, path, items):
        super().__init__()
        self.path, self.items, self.saved = path, items, items

    def compose(self):
        yield Header()
        yield Static("還沒有 agent. 按 a 新增.", id="empty")
        yield DataTable(cursor_type="row")
        yield Footer()

    def on_mount(self):
        self.table = self.query_one(DataTable)
        self.table.add_columns("名字", "Provider", "Model", "Effort", "CLI")
        self.show_items(0)

    def show_items(self, row):
        """重新顯示清單, 並把游標移到 row."""
        agents = parse_agents(self.items)[0] if self.items else []
        self.query_one("#empty").display = not agents
        self.table.clear()
        for agent in agents:
            status = "已安裝" if agent.path else f"找不到指令 {agent.cli}"
            cells = (agent.name, agent.provider, agent.model, agent.effort or "-", status)
            self.table.add_row(*map(Text, cells))  # Text 不會解析內容中的 markup
        self.table.move_cursor(row=row)

    def change(self, items, row):
        """套用新的清單. 預設的名字依順序編號, 所以刪除和移動也可能造成名字重複."""
        try:
            if items:
                parse_agents(items)
        except SettingsError as err:
            self.notify(str(err), title="無法修改", severity="error", markup=False)
            return
        self.items = items
        self.show_items(row)

    def open_form(self, title, item, row):
        """編輯第 row 個 agent. row 等於目前的數量時是新增."""
        def replaced(new):
            return [*self.items[:row], new, *self.items[row + 1:]]

        def done(new):
            if new is not None:
                self.change(replaced(new), row)

        self.push_screen(AgentForm(title, item, lambda new: parse_agents(replaced(new))), done)

    def action_add(self):
        self.open_form("新增 agent", {}, len(self.items))

    @on(DataTable.RowSelected)
    def action_edit(self):
        if self.items:
            row = self.table.cursor_row
            self.open_form("編輯 agent", self.items[row], row)

    def action_delete(self):
        if self.items:
            row = self.table.cursor_row
            self.change([*self.items[:row], *self.items[row + 1:]], row)

    def action_move(self, step):
        row = self.table.cursor_row
        target = row + step
        if self.items and 0 <= target < len(self.items):
            items = [*self.items]
            items[row], items[target] = items[target], items[row]
            self.change(items, target)

    def action_save(self):
        if not self.items:
            self.notify("至少要有一個 agent. 按 a 新增.", title="無法儲存", severity="error")
            return
        try:
            write_items(self.path, self.items)
        except OSError as err:
            self.notify(str(err), title="無法儲存", severity="error", markup=False)
            return
        self.exit(parse_agents(self.items)[0])

    def action_quit(self):
        if self.items == self.saved:
            self.exit()
        elif not isinstance(self.screen, ConfirmQuit):
            self.push_screen(ConfirmQuit(), lambda leave: self.exit() if leave else None)


def main():
    items = []
    if AGENTS_FILE.exists():
        try:
            items = read_items(AGENTS_FILE)
            parse_agents(items)
        except SettingsError as err:
            sys.exit(f"{err}\n請先修正或刪除 {AGENTS_FILE}, 再執行 uv run setup")
    agents = SetupApp(AGENTS_FILE, items).run()
    if agents is None:
        print("沒有儲存任何修改")
        return
    print(f"已寫入 {AGENTS_FILE}")
    missing = dict.fromkeys(agent.cli for agent in agents if not agent.path)
    if missing:
        print(f"啟動前請先安裝: {', '.join(missing)}")
    print("啟動聊天室: uv run server")
