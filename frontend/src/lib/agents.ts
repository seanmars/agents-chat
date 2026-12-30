import { shallowRef } from "vue";
import type { Agent } from "../api";

/** agents.toml 中的 agent, 由 useChats 載入. */
export const agents = shallowRef<Agent[]>([]);
