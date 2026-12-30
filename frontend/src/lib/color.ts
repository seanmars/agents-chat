// 只決定顏色. 舊對話可能有這次沒參與的 agent
const COLORED = ["Claude", "Codex", "Gemini"];

/** 元素的 --c, 由 style.css 使用. */
export const colorOf = (name: string) => ({
  "--c": `var(--${COLORED.includes(name) ? name : "me"})`,
});
