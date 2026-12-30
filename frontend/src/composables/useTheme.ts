import { computed, onScopeDispose, ref } from "vue";

type Theme = "light" | "dark";

/** 淺色或深色主題. 使用者選擇之前跟隨系統設定. */
export function useTheme() {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  const systemDark = ref(system.matches);
  // index.html 在畫面出現前已套用儲存的選擇
  const chosen = ref(root.dataset.theme as Theme | undefined);
  const theme = computed<Theme>(() => chosen.value ?? (systemDark.value ? "dark" : "light"));

  function toggle() {
    chosen.value = theme.value === "dark" ? "light" : "dark";
    root.dataset.theme = chosen.value;
    try {
      localStorage.setItem("theme", chosen.value);
    } catch {} // 瀏覽器可能停用 localStorage
  }

  const update = () => (systemDark.value = system.matches);
  system.addEventListener("change", update);
  onScopeDispose(() => system.removeEventListener("change", update));
  return { theme, toggle };
}
