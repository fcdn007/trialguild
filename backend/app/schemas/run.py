"""运行流水线的请求模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    cycles: int = Field(default=2, ge=1, le=10, description="外循环进化轮数")
    request: str = Field(
        default="",
        description="试验需求描述；留空则使用内置 T2DM+CKD(Sotagliflozin) 案例",
    )
