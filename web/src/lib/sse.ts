import type { RunError, RunRequest, RunResult } from "./types";

const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH || "";
const API_BASE = `${BASE_PATH}/api/v1`;

export type RunHandlers = {
  onLog?: (message: string) => void;
  onDone?: (result: RunResult) => void;
  onError?: (err: RunError) => void;
};

/** 逐帧解析 SSE（event: x / data: {...} / 空行分隔），支持 POST body。 */
export async function streamRun(
  body: RunRequest,
  handlers: RunHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/run/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`HTTP ${res.status}: ${await res.text().catch(() => "")}`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary = buffer.indexOf("\n\n");
    while (boundary >= 0) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      boundary = buffer.indexOf("\n\n");
      if (!raw.trim() || raw.startsWith(":")) continue; // 心跳帧

      let event = "message";
      const dataLines: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (!dataLines.length) continue;
      let data: unknown = dataLines.join("\n");
      try { data = JSON.parse(data as string); } catch { /* 保留字符串 */ }

      switch (event) {
        case "log": handlers.onLog?.((data as { message?: string })?.message ?? ""); break;
        case "done": handlers.onDone?.(data as RunResult); break;
        case "error": handlers.onError?.(data as RunError); break;
      }
    }
  }
}
