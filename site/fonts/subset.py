# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools[woff]"]
# ///
"""修改網站文字後執行 `uv run site/fonts/subset.py`, 重新產生只含所需文字的字型. 需要網路."""
import string
import tempfile
import urllib.request
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

FONTS = Path(__file__).resolve().parent
SITE = FONTS.parent
SOURCE = "https://raw.githubusercontent.com/google/fonts/main/ofl"
PAGE_TEXT = "".join((SITE / name).read_text(encoding="utf-8") for name in ("index.html", "main.js"))
CODE_TEXT = string.printable


def build(folder, file, output, text, weights):
    with tempfile.TemporaryDirectory() as temp:
        source = Path(temp) / "source.ttf"
        urllib.request.urlretrieve(f"{SOURCE}/{folder}/{file}", source)
        font = TTFont(source, lazy=False)
    options = subset.Options(flavor="woff2", layout_features=["kern", "mark", "ccmp", "locl"])
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text)
    subsetter.subset(font)
    font = instancer.instantiateVariableFont(font, {"wght": weights})
    subset.save_font(font, FONTS / f"{output}.woff2", options)
    urllib.request.urlretrieve(f"{SOURCE}/{folder}/OFL.txt", FONTS / f"{output}.OFL.txt")


build("chirongoroundtc", "ChironGoRoundTC%5Bwght%5D.ttf", "chiron-goround-tc",
      PAGE_TEXT + string.printable, (500, 900))
build("jetbrainsmono", "JetBrainsMono%5Bwght%5D.ttf", "jetbrains-mono", CODE_TEXT, (500, 800))
