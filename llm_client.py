"""DeepSeek Flash（云端）LLM 客户端。

接口刻意对齐 langchain 的 ChatOllama 用法，让内/外循环各节点无需改动：
- .invoke(prompt)                 prompt 可以是 str 或 [SystemMessage, HumanMessage]
- .with_structured_output(schema)  返回可 .invoke(messages) 的 runnable

云端模型是推理模型（响应里 content 与 reasoning_content 分开），这里只取 content。
结构化输出走 response_format=json_object + 把 JSON Schema 塞进系统提示，再由
pydantic 校验；失败时重试一次。
"""
import json
import os
import re

import httpx
from langchain_core.messages import SystemMessage
from pydantic import BaseModel

BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")


def _api_key() -> str:
    # 惰性读取：config.py 的 load_dotenv 可能在本模块 import 之后才执行，
    # 所以在请求时再取环境变量，避免拿到空 key。
    return os.getenv("DEEPSEEK_API_KEY", "")


class ChatResult:
    def __init__(self, content: str):
        self.content = content


class DeepSeekChat:
    def __init__(self, model: str = None, temperature: float = 0.0,
                 format_json: bool = False, num_predict: int = None):
        self.model = model or MODEL
        self.temperature = temperature
        self.format_json = format_json
        self.num_predict = num_predict

    # -- 内部 -----------------------------------------------------------------
    def _messages(self, prompt):
        if isinstance(prompt, str):
            return [{"role": "user", "content": prompt}]
        out = []
        for m in prompt:
            role = "system" if isinstance(m, SystemMessage) else "user"
            out.append({"role": role, "content": str(m.content)})
        return out

    def _completion(self, messages, response_format=None, max_tokens=None,
                    temperature=None):
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if response_format is not None:
            body["response_format"] = response_format
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        r = httpx.post(
            f"{BASE_URL}/chat/completions",
            headers={"Authorization": f"Bearer {_api_key()}"},
            json=body,
            timeout=httpx.Timeout(180.0, connect=30.0),
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

    # -- 公开接口 -------------------------------------------------------------
    def invoke(self, prompt):
        fmt = {"type": "json_object"} if self.format_json else None
        return ChatResult(self._completion(
            self._messages(prompt), response_format=fmt,
            max_tokens=self.num_predict))

    def with_structured_output(self, schema, method: str = "json_schema"):
        return _Structured(self, schema)


class _Structured:
    def __init__(self, chat: DeepSeekChat, schema):
        self.chat = chat
        self.schema = schema

    def invoke(self, messages):
        msgs = self.chat._messages(messages)
        schema_str = json.dumps(self.schema.model_json_schema(), ensure_ascii=False)
        instruction = (
            "You must answer with ONLY a single valid JSON object that exactly "
            "matches the JSON Schema below. No markdown fences, no commentary, "
            "no trailing text. Field names and enum values must match exactly.\n"
            f"JSON SCHEMA:\n{schema_str}"
        )
        msgs.append({"role": "system", "content": instruction})
        raw = self.chat._completion(msgs, response_format={"type": "json_object"})
        data = self._parse(raw)
        try:
            return self.schema.model_validate(data)
        except Exception:
            # 重试一次：把校验错误回喂，让模型修正
            msgs.append({"role": "assistant", "content": raw})
            msgs.append({"role": "user", "content": (
                "That output did not validate against the schema. Return a "
                "corrected JSON object matching the schema exactly.")})
            raw2 = self.chat._completion(msgs, response_format={"type": "json_object"})
            return self.schema.model_validate(self._parse(raw2))

    @staticmethod
    def _parse(raw: str):
        t = (raw or "").strip()
        # 去掉 markdown 围栏
        t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.IGNORECASE | re.MULTILINE).strip()
        # 取第一个 { ... } 平衡块（防模型多输出尾巴）
        start = t.find("{")
        if start >= 0:
            depth = 0
            for i in range(start, len(t)):
                if t[i] == "{":
                    depth += 1
                elif t[i] == "}":
                    depth -= 1
                    if depth == 0:
                        t = t[start:i + 1]
                        break
        return json.loads(t)
