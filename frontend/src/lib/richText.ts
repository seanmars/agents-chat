export type Token = { type: "text" | "code" | "bold" | "mention" | "block"; text: string };

const INLINE =
  /`([^`\n]+)`|\*\*([^*\n]+)\*\*|(?<![A-Za-z0-9._%+-])@(claude|codex|gemini|all|全部)(?![A-Za-z0-9_-])/gi;
const CODE_BLOCK = /```[^\n]*\n([\s\S]*?)```/;

export function parseRichText(text: string): Token[] {
  // split 的結果中, 奇數位置是 code block 的內容
  return text
    .split(CODE_BLOCK)
    .flatMap((part, i) =>
      i % 2 ? [{ type: "block" as const, text: part.replace(/\n$/, "") }] : parseInline(part),
    );
}

function parseInline(text: string): Token[] {
  const tokens: Token[] = [];
  let last = 0;
  for (const match of text.matchAll(INLINE)) {
    const [whole, code, bold] = match;
    tokens.push({ type: "text", text: text.slice(last, match.index) });
    last = match.index + whole.length;
    if (code) tokens.push({ type: "code", text: code });
    else if (bold) tokens.push({ type: "bold", text: bold });
    else tokens.push({ type: "mention", text: whole });
  }
  tokens.push({ type: "text", text: text.slice(last) });
  return tokens;
}
