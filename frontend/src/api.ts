import type { UIMessage } from "ai";

export type Reply = {
  who: string;
  text: string; // 到目前為止的完整發言
  status: "queued" | "thinking" | "streaming" | "done" | "error";
  message?: number; // 完成後的 messages.id
  time?: string;
};
/** 一則 assistant 訊息是一個 turn, 每位 agent 的每次發言是一個 data-reply part. */
export type RoomMessage = UIMessage<{ time?: string }, { reply: Reply }>;

export type Agent = {
  name: string;
  installed: boolean;
  provider: string;
  model: string;
  effort: string | null; // null 代表這個 model 不能設定 effort
};
export type ChatItem = {
  id: number;
  title: string;
  updated: string;
  busy: boolean;
  last: number | null; // 最後一則訊息的 messages.id
  folder: string; // 這個對話的 agent 可讀寫的資料夾
  snippet?: string;
};
export type SendOptions = { chain: number; parallel: boolean };

export const MAX_UPLOAD = 50 * 1024 * 1024; // 要和後端的 config.py 相同

export const streamPath = (chat: number | string) => `/api/chats/${chat}/stream`;

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

const post = <T>(path: string, data: object) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });

export const getAgents = () => request<Agent[]>("/api/agents");
export const getChats = () => request<ChatItem[]>("/api/chats");
export const searchChats = (text: string) =>
  request<ChatItem[]>(`/api/chats?${new URLSearchParams({ q: text })}`);
export const createChat = (text: string) => post<{ id: number }>("/api/chats", { text });
export const getHistory = (chat: number) => request<RoomMessage[]>(`/api/chats/${chat}`);
export const getFiles = (chat: number) => request<string[]>(`/api/chats/${chat}/files`);
/** 把檔案存入對話的資料夾. 同名時後端會改名, 所以要使用回傳的 path. */
export const uploadFile = (chat: number, file: File) =>
  request<{ path: string }>(`/api/chats/${chat}/files?${new URLSearchParams({ name: file.name })}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
export const stopChat = (chat: number) => post(`/api/chats/${chat}/stop`, {});
export const deleteChat = (chat: number) => request(`/api/chats/${chat}`, { method: "DELETE" });
