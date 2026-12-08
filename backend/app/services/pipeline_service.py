"""流水线服务：在后台线程跑 run_pipeline，把 stdout 逐行转发成 SSE 进度事件。

流水线核心模块（pipeline/knowledge/agents/...）位于仓库根目录，通过 PYTHONPATH
或此处 sys.path 兜底导入。
"""
from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path
from typing import Iterator

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import TEST_REQUEST, run_pipeline  # noqa: E402


class _Tee:
    """把 print 输出同时写到真实 stdout，并逐行压入事件队列。"""

    def __init__(self, q: "queue.Queue[dict]") -> None:
        self._q = q
        self._real = sys.stdout
        self._buf = ""

    def write(self, s: str) -> int:
        self._real.write(s)
        self._buf += s
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                self._q.put({"event": "log", "data": {"message": line}})
        return len(s)

    def flush(self) -> None:
        self._real.flush()
        if self._buf.strip():
            self._q.put({"event": "log", "data": {"message": self._buf}})
            self._buf = ""


def stream_pipeline_events(
    cycles: int, request: str | None = None, heartbeat: float = 15.0
) -> Iterator[dict]:
    """启动后台流水线，yield 事件 dict {event, data}。

    事件：log(进度行) / done(完整结果) / error / ping(心跳)。
    主线程每 heartbeat 秒检查一次队列，超时则发 ping 保活。
    """
    req = (request or "").strip() or TEST_REQUEST
    q: "queue.Queue[dict]" = queue.Queue()

    def _worker() -> None:
        old = sys.stdout
        sys.stdout = _Tee(q)
        try:
            result = run_pipeline(cycles=cycles, request=req)
            q.put({"event": "done", "data": result})
        except Exception as exc:  # noqa: BLE001 - 以事件形式上报给前端
            q.put({"event": "error", "data": {
                "code": type(exc).__name__, "message": str(exc)}})
        finally:
            sys.stdout = old

    threading.Thread(target=_worker, daemon=True).start()

    while True:
        try:
            item = q.get(timeout=heartbeat)
        except queue.Empty:
            yield {"event": "ping", "data": None}
            continue
        yield item
        if item["event"] in ("done", "error"):
            break
