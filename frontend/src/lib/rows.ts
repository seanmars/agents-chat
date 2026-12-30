import type { Reply, RoomMessage } from "../api";

export const USER = "使用者";
export type Row = Reply & { key: string };

export const isFinished = (reply: Reply) => reply.status === "done" || reply.status === "error";

const repliesOf = (message: RoomMessage) =>
  message.parts.flatMap((part) =>
    part.type === "data-reply" ? [{ ...part.data, key: `${message.id}/${part.id}` }] : [],
  );

export const textOf = (message: RoomMessage) =>
  message.parts.map((part) => (part.type === "text" ? part.text : "")).join("");

/** 把訊息攤平成畫面上的列. 完成的發言依完成順序排在發言中的上方, 排隊中的不顯示. */
export function toRows(messages: RoomMessage[]): Row[] {
  return messages.flatMap((message): Row[] => {
    if (message.role === "user") {
      const time = message.metadata?.time;
      return [{ key: message.id, who: USER, text: textOf(message), status: "done", time }];
    }
    const replies = repliesOf(message);
    const finished = replies.filter(isFinished).sort((a, b) => a.message! - b.message!);
    const speaking = replies.filter((r) => r.status === "thinking" || r.status === "streaming");
    // 完成後改用 messages.id 當 key, 重新載入歷史時才不會重建元素
    return [...finished.map((r) => ({ ...r, key: `m${r.message}` })), ...speaking];
  });
}

/** 最後一個 turn 中還沒完成的發言. */
export const unfinished = (messages: RoomMessage[]) =>
  (messages.at(-1) ? repliesOf(messages.at(-1)!) : []).filter((reply) => !isFinished(reply));
