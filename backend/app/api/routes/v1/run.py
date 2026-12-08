"""运行流水线 + 结果 / 产物接口。"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from app.core.config import get_settings
from app.schemas.run import RunRequest
from app.services.pipeline_service import stream_pipeline_events
from app.streaming.sse import SSE_HEADERS, comment, encode

router = APIRouter(tags=["run"])


@router.post("/run/stream")
def run_stream(body: RunRequest) -> StreamingResponse:
    """SSE 流式运行完整流水线：事件 meta/log/ping/done/error。"""

    def gen():
        yield encode("meta", {"cycles": body.cycles, "request": body.request})
        for item in stream_pipeline_events(body.cycles, body.request):
            if item["event"] == "ping":
                yield comment("ping")
            else:
                yield encode(item["event"], item["data"])

    return StreamingResponse(
        gen(), media_type="text/event-stream; charset=utf-8", headers=SSE_HEADERS
    )


@router.get("/results")
def get_results() -> dict:
    """返回上一次完整运行的结果（页面刷新后可回看）。"""
    settings = get_settings()
    p = settings.artifacts_dir / "last_run.json"
    if not p.exists():
        return {"available": False}
    data = json.loads(p.read_text(encoding="utf-8"))
    data["available"] = True
    return data


@router.get("/artifacts/{name}")
def get_artifact(name: str) -> FileResponse:
    """返回流水线产物图片（PNG）。防目录穿越：只允许 artifacts_dir 直属文件。"""
    settings = get_settings()
    root = settings.artifacts_dir.resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_file():
        raise HTTPException(status_code=404, detail="artifact not found")
    return FileResponse(path)
