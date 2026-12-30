import { agents } from "./agents";

const COLORS = 6; // style.css 中 --agent-N 的數量

/** 元素的 --c, 由 style.css 使用. 依 agents.toml 的順序分配, 沒參與的名字使用一般文字的顏色. */
export function colorOf(name: string) {
  const lower = name.toLowerCase();
  const index = agents.value.findIndex((agent) => agent.name.toLowerCase() === lower);
  return { "--c": index < 0 ? "var(--me)" : `var(--agent-${(index % COLORS) + 1})` };
}
