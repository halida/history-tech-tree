#!/usr/bin/env python3
"""极简 OpenAI 兼容客户端，读取本机 OpenCode 配置里的 magpie provider。"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

CFG_PATHS = [
    Path.home() / ".config/opencode/opencode.json",
    Path.home() / ".config/opencode/opencode.jsonc",
]


def _load_provider() -> dict:
    for p in CFG_PATHS:
        if not p.exists():
            continue
        try:
            cfg = json.loads(p.read_text())
        except Exception:
            continue
        s = cfg.get("providers", {}).get("magpie", {}).get("settings", {})
        if s.get("baseURL") and s.get("apiKey"):
            return s
    raise RuntimeError("找不到可用的 magpie provider 配置")


_PROVIDER: dict | None = None


def extract_json(text: str) -> Any:
    """从模型回复里提取第一个完整的 JSON 对象或数组。"""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        return json.loads(text)
    except Exception:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise ValueError("回复中没有 JSON")
    start = min(starts)
    opener = text[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("JSON 不完整")


def chat(
    prompt: str,
    *,
    model: str = "deepseek/deepseek-flash",
    system: str | None = None,
    temperature: float = 0.4,
    max_tokens: int = 8000,
    timeout: int = 300,
    json_mode: bool = False,
    retries: int = 3,
) -> tuple[str, dict]:
    global _PROVIDER
    if _PROVIDER is None:
        _PROVIDER = _load_provider()
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = json.dumps(body).encode()
    url = _PROVIDER["baseURL"].rstrip("/") + "/chat/completions"
    last_err: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Authorization": "Bearer " + _PROVIDER["apiKey"],
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.load(r)
            choice = resp["choices"][0]
            return choice["message"].get("content") or "", resp.get("usage") or {}
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode()[:300]
            except Exception:
                pass
            last_err = RuntimeError(f"HTTP {e.code}: {detail}")
            if e.code in (400, 401, 403, 404):
                raise last_err
        except Exception as e:  # noqa: BLE001
            last_err = e
        time.sleep(2 + attempt * 3)
    raise RuntimeError(f"LLM 调用失败: {last_err}")
