"""讀取, 檢查和寫入 agents.toml."""
import json
import re
import tomllib

from ..config import USER
from ..mentions import ALL
from .catalog import DEFAULT_EFFORT, MODELS
from .registry import build_agent

KEYS = ("provider", "model", "effort", "name")
NAME = re.compile(r"[\w-]+")  # 前端的 @ 選單也使用這個範圍, 請見 Composer.vue
RESERVED = {*ALL, USER, "你"}


class SettingsError(ValueError):
    """agents.toml 不存在或內容錯誤. 訊息直接顯示給使用者."""


def load_agents(path):
    """回傳 (agent 的 list, 警告的 list)."""
    return parse_agents(read_items(path))


def read_items(path):
    """回傳檔案中每個 [[agents]] 的原始內容, 還沒有檢查."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))  # 記事本可能會加上 BOM
    except FileNotFoundError:
        raise SettingsError(
            f"找不到 {path}。請執行 uv run setup 建立,或複製 agents.example.toml 為 agents.toml") from None
    except (OSError, ValueError) as err:
        raise SettingsError(f"無法讀取 {path}:{err}") from None
    items = data.pop("agents", None)
    if data:
        raise SettingsError(f"agents.toml 有不支援的設定:{', '.join(data)}。只能使用 [[agents]]")
    return items


def parse_agents(items):
    """檢查全部的 [[agents]], 回傳 (agent 的 list, 警告的 list)."""
    if not isinstance(items, list) or not items:
        raise SettingsError("agents.toml 至少要有一個 [[agents]]")

    agents, warnings, counts = [], [], {}
    for number, item in enumerate(items, 1):
        try:
            agent, warning = _parse(item, counts)
            if agent.name.casefold() in {a.name.casefold() for a in agents}:
                raise SettingsError(f"name {agent.name!r} 重複 (不分大小寫)")
        except SettingsError as err:
            raise SettingsError(f"agents.toml 第 {number} 個 agent:{err}") from None
        agents.append(agent)
        if warning:
            warnings.append(f"{agent.name}:{warning}")
    return agents, warnings


def write_items(path, items):
    """寫入 agents.toml. items 必須先通過 parse_agents 的檢查."""
    blocks = ["# 由 uv run setup 產生. 參數說明請見 README.md\n"]
    for item in items:
        # JSON 字串的跳脫方式和 TOML 的 basic string 相容
        lines = [f"{key} = {json.dumps(item[key], ensure_ascii=False)}\n"
                 for key in KEYS if key in item]
        blocks.append("".join(["[[agents]]\n", *lines]))
    path.write_text("\n".join(blocks), encoding="utf-8")


def _parse(item, counts):
    """解析一個 [[agents]], 回傳 (agent, 警告). counts 是各 provider 目前的數量."""
    if not isinstance(item, dict):
        raise SettingsError("格式錯誤,請使用 [[agents]]")
    for key, value in item.items():
        if key not in KEYS:
            raise SettingsError(f"不支援的參數 {key}。可用的參數:{', '.join(KEYS)}")
        if not isinstance(value, str) or not value.strip():
            raise SettingsError(f"{key} 必須是文字,而且不能是空的")
    provider, model = item.get("provider"), item.get("model")
    if provider not in MODELS:
        raise SettingsError(f"provider 必須是 {', '.join(MODELS)} 其中之一,目前是 {provider!r}")
    if model is None:
        raise SettingsError(f"沒有設定 model。{provider} 可用的 model:{', '.join(MODELS[provider])}")
    effort, warning = _effort(provider, model, item.get("effort"))
    counts[provider] = counts.get(provider, 0) + 1
    name = item.get("name", f"{provider}{counts[provider]}")
    if not NAME.fullmatch(name):
        raise SettingsError(f"name {name!r} 只能使用文字, 數字, _ 和 -")
    if name.casefold() in RESERVED:
        raise SettingsError(f"name 不能使用保留字 {name!r}")
    return build_agent(name, provider, model, effort), warning


def _effort(provider, model, effort):
    """檢查 effort 並補上預設值, 回傳 (effort, 警告)."""
    efforts = MODELS[provider].get(model)
    if efforts is None:  # 可能是新推出的 model, 交給 CLI 判斷
        return effort or DEFAULT_EFFORT, f"model {model} 不在已知清單中,無法事先檢查 model 和 effort"
    if not efforts:
        if effort:
            raise SettingsError(f"{model} 不能設定 effort,請移除這個參數")
        return None, None
    effort = effort or DEFAULT_EFFORT
    if effort not in efforts:
        raise SettingsError(f"{model} 不支援 effort {effort!r}。可用的 effort:{', '.join(efforts)}")
    return effort, None
