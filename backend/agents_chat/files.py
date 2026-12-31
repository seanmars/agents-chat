"""對話資料夾中的檔案: 列出和存入."""
import os
import re
from pathlib import Path

SKIPPED_FOLDERS = {"node_modules", "__pycache__"}
MAX_LISTED = 5000
UNSAFE = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)\s*(\.|$)", re.I)  # Windows 的裝置名稱


def list_files(folder):
    """回傳相對於 folder 的路徑, 以 / 分隔. 略過隱藏的資料夾和相依套件."""
    found = []
    for parent, folders, names in os.walk(folder):
        folders[:] = sorted(f for f in folders if f not in SKIPPED_FOLDERS and not f.startswith("."))
        found += [(Path(parent) / name).relative_to(folder).as_posix() for name in sorted(names)]
        if len(found) >= MAX_LISTED:
            break
    return found[:MAX_LISTED]


def save_file(folder, name, data):
    """存入檔案, 回傳實際的檔名. 同名時加上序號, 不覆蓋原有的檔案."""
    folder.mkdir(parents=True, exist_ok=True)
    safe = Path(_safe_name(name))
    stem, suffix = safe.stem[:80], safe.suffix[:20]
    number = 0
    while True:
        target = folder / (f"{stem}-{number}{suffix}" if number else stem + suffix)
        try:
            with target.open("xb") as file:
                file.write(data)
            return target.name
        except FileExistsError:
            number += 1


def _safe_name(name):
    name = UNSAFE.sub("_", re.split(r"[/\\]", name)[-1]).strip(" .") or "file"
    return "_" + name if RESERVED.match(name) else name
