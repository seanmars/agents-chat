"""解析訊息中的 @ 點名."""
import re

MENTION = re.compile(
    r"(?<![A-Za-z0-9._%+-])@(claude|codex|gemini|all|全部)(?![A-Za-z0-9_-])", re.I)


def find_mentions(text, names):
    """依出現順序回傳被 @ 的 agent, 只限 names 中的成員. @all 代表全部成員."""
    found = []
    for tag in MENTION.findall(text):
        tag = tag.lower()
        tagged = names if tag in ("all", "全部") else [tag.capitalize()]
        found += [n for n in tagged if n in names and n not in found]
    return found
