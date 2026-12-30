"""解析訊息中的 @ 點名."""
import re

ALL = ("all", "全部")


def _pattern(names):
    # 較長的名字優先, 避免名字的開頭是另一個名字時認錯
    tags = sorted((*names, *ALL), key=len, reverse=True)
    return re.compile(
        rf"(?<![A-Za-z0-9._%+-])@({'|'.join(map(re.escape, tags))})(?![A-Za-z0-9_-])", re.I)


def find_mentions(text, names):
    """依出現順序回傳被 @ 的 agent, 只限 names 中的成員. @all 代表全部成員."""
    known = {name.casefold(): [name] for name in names} | dict.fromkeys(ALL, names)
    found = []
    for tag in _pattern(names).findall(text):
        found += [n for n in known.get(tag.casefold(), []) if n not in found]
    return found


def strip_mentions(text, names):
    """移除對 names 中成員的 @ 點名."""
    return _pattern(names).sub(" ", text)
