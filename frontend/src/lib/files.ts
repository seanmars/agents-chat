import { parseRichText } from "./richText";

const SPACE = /\s/;

/** 插入訊息的 @檔案. 有空白或會被當成點名的路徑要加引號. */
export function fileMention(path: string, names: string[]) {
  const tokens = parseRichText("@" + path, names);
  const quoted = SPACE.test(path) || tokens.some((token) => token.type === "mention");
  return quoted ? `@"${path}"` : "@" + path;
}

/** 找出路徑包含 query 的檔案. 檔名開頭符合的優先, 其次是路徑開頭符合的. */
export function searchFiles(files: string[], query: string) {
  const wanted = query.toLowerCase();
  const rank = (path: string) => {
    const lower = path.toLowerCase();
    if (lower.slice(lower.lastIndexOf("/") + 1).startsWith(wanted)) return 0;
    return lower.startsWith(wanted) ? 1 : 2;
  };
  return files
    .filter((path) => path.toLowerCase().includes(wanted))
    .sort((a, b) => rank(a) - rank(b));
}
