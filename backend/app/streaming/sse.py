"""SSE 编码：把 (event, data) 序列化成 text/event-stream 帧（手写，零依赖）。"""
from __future__ import annotations

import json
from typing import Any, AsyncIterator, Iterable

SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
    "Content-Type": "text/event-stream; charset=utf-8",
}


def encode(event: str, data: Any, event_id: str | None = None) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    lines = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    for line in payload.splitlines() or [""]:
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"


def comment(text: str = "ping") -> str:
    return f": {text}\n\n"


async def sse_stream(events: Iterable[dict] | AsyncIterator[dict]) -> AsyncIterator[str]:
    if hasattr(events, "__aiter__"):
        async for item in events:  # type: ignore[union-attr]
            yield encode(item["event"], item.get("data"), item.get("id"))
    else:
        for item in events:  # type: ignore[union-attr]
            yield encode(item["event"], item.get("data"), item.get("id"))
