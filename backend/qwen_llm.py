"""Alibaba Cloud Qwen (DashScope OpenAI-compatible) client for the P&B AI chat."""
import base64
import hashlib
import os

import httpx
from cryptography.fernet import Fernet

QWEN_DEFAULT_BASE = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
QWEN_DEFAULT_MODEL = "qwen-turbo"


async def resolve_qwen_config(db):
    """Return {api_key, base_url, model} from db.llm_settings _id:'qwen', or None if unset."""
    doc = await db.llm_settings.find_one({"_id": "qwen"}) or {}
    if not doc.get("api_key"):
        return None
    try:
        f = Fernet(base64.urlsafe_b64encode(hashlib.sha256(os.environ["JWT_SECRET"].encode()).digest()))
        key = f.decrypt(doc["api_key"].encode()).decode()
    except Exception:
        return None
    return {"api_key": key,
            "base_url": doc.get("base_url") or QWEN_DEFAULT_BASE,
            "model": doc.get("model") or QWEN_DEFAULT_MODEL}


async def qwen_chat_messages(cfg: dict, messages: list) -> str:
    url = f"{(cfg.get('base_url') or QWEN_DEFAULT_BASE).rstrip('/')}/chat/completions"
    payload = {"model": cfg.get("model") or QWEN_DEFAULT_MODEL,
               "messages": messages, "stream": False, "temperature": 0.2}
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as cx:
        r = await cx.post(url, headers={"Authorization": f"Bearer {cfg['api_key']}"}, json=payload)
    if r.is_error:
        raise RuntimeError(f"Qwen (DashScope) request failed: HTTP {r.status_code} {r.text[:300]}")
    data = r.json()
    return str((data.get("choices") or [{}])[0].get("message", {}).get("content", ""))
