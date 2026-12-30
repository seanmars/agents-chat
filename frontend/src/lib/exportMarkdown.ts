import type { Row } from "./rows";

/** 把對話下載成 Markdown 檔案. */
export function exportMarkdown(title: string, rows: Row[]) {
  const messages = rows.map(({ who, time, text }) => `## ${who} (${time?.slice(0, 16)})\n\n${text}\n`);
  const markdown = `# ${title}\n\n` + messages.join("\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([markdown], { type: "text/markdown" }));
  link.download = title.replace(/[\\/:*?"<>|]/g, " ").trim() + ".md";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
