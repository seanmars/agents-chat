"""各 provider 已知的 model, 以及每個 model 可用的 effort.

2026-12-30 依下列來源確認. CLI 更新後請重新確認:
- claude: https://code.claude.com/docs/en/model-config
- codex: codex app-server 的 model/list
- antigravity: agy models (model 名稱最後的 effort 改用 --effort 指定)"""

_TO_HIGH = ("low", "medium", "high")
_TO_XHIGH = (*_TO_HIGH, "xhigh")
_TO_MAX = (*_TO_XHIGH, "max")
_TO_ULTRA = (*_TO_MAX, "ultra")
_NO_XHIGH = (*_TO_HIGH, "max")

DEFAULT_EFFORT = "medium"

# provider -> model -> 可用的 effort. 空的 tuple 代表這個 model 不能設定 effort
MODELS = {
    "claude": {
        # 別名, 由 CLI 對應到該系列的最新版本
        "fable": _TO_MAX,
        "opus": _TO_MAX,
        "sonnet": _TO_MAX,
        "haiku": _TO_MAX,
        "claude-fable-5-2": _TO_MAX,
        "claude-fable-5-1": _TO_MAX,
        "claude-fable-5": _TO_MAX,
        "claude-opus-5-6": _TO_MAX,
        "claude-opus-5-5": _TO_MAX,
        "claude-opus-5": _TO_MAX,
        "claude-opus-4-8": _TO_MAX,
        "claude-opus-4-7": _TO_MAX,
        "claude-opus-4-6": _NO_XHIGH,
        "claude-sonnet-5-6": _TO_MAX,
        "claude-sonnet-5-5": _TO_MAX,
        "claude-sonnet-5": _TO_MAX,
        "claude-sonnet-4-6": _NO_XHIGH,
        "claude-haiku-5-5": _TO_MAX,
    },
    "codex": {
        "gpt-6.3-astra": (*_TO_ULTRA, "persistent"),
        "gpt-6.2-astra": _TO_ULTRA,
        "gpt-6.2-sol": _TO_ULTRA,
        "gpt-6.1-terra": _TO_ULTRA,
        "gpt-6.1-sol": _TO_ULTRA,
        "gpt-6-astra": _TO_ULTRA,
        "gpt-6-sol": _TO_ULTRA,
        "gpt-6-luna": _TO_MAX,
        "gpt-5.6-luna": _TO_MAX,
    },
    "antigravity": {
        "gemini-4-neon": _TO_XHIGH,
        "gemini-4-carbon": _TO_HIGH,
        "gemini-helium": _TO_XHIGH,
        "gemini-4-hydrogen": _TO_XHIGH,
        "gemini-pro-orchestrator-neon": (),
        "gemini-pro-orchestrator": (),
        "claude-opus-5-5": _TO_HIGH,
        "claude-sonnet-5-5": _TO_HIGH,
    },
}
