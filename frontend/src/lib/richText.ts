export type Token = { type: "text" | "code" | "bold" | "mention" | "block"; text: string };

const CODE_BLOCK = /```[^\n]*\n([\s\S]*?)```/;

/** 行內格式. 名字只有文字, 數字, _ 和 -, 不需要跳脫. 規則和後端的 mentions.py 相同. */
function inlinePattern(names: string[]) {
  const tags = [...names, "all", "全部"].sort((a, b) => b.length - a.length).join("|");
  return new RegExp(
    "`([^`\\n]+)`|\\*\\*([^*\\n]+)\\*\\*|" +
      `(?<![A-Za-z0-9._%+-])@(?:("[^"\\n]+")|(?:${tags})(?![A-Za-z0-9_-]))`,
    "gi",
  );
}

/** names 是可以被 @ 的 agent. */
export function parseRichText(text: string, names: string[]): Token[] {
  const inline = inlinePattern(names);
  // split 的結果中, 奇數位置是 code block 的內容
  return text
    .split(CODE_BLOCK)
    .flatMap((part, i) =>
      i % 2 ? [{ type: "block" as const, text: part.replace(/\n$/, "") }] : parseInline(part, inline),
    );
}

function parseInline(text: string, inline: RegExp): Token[] {
  const tokens: Token[] = [];
  let last = 0;
  for (const match of text.matchAll(inline)) {
    const [whole, code, bold, file] = match;
    tokens.push({ type: "text", text: text.slice(last, match.index) });
    last = match.index + whole.length;
    if (code) tokens.push({ type: "code", text: code });
    else if (bold) tokens.push({ type: "bold", text: bold });
    else if (file) tokens.push({ type: "text", text: whole });
    else tokens.push({ type: "mention", text: whole });
  }
  tokens.push({ type: "text", text: text.slice(last) });
  return tokens;
}
