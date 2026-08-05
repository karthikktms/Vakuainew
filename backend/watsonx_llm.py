"""IBM watsonx.ai chat client for the SDAIA ALLaM model."""
import time

import httpx

WATSONX_DEFAULT_URL = "https://us-south.ml.cloud.ibm.com"
WATSONX_API_VERSION = "2025-02-25"

_token_cache: dict[str, tuple[str, float]] = {}


async def _iam_token(client: httpx.AsyncClient, api_key: str) -> str:
    cached = _token_cache.get(api_key)
    if cached and time.time() < cached[1] - 60:
        return cached[0]
    r = await client.post(
        "https://iam.cloud.ibm.com/identity/token",
        data={"grant_type": "urn:ibm:params:oauth:grant-type:apikey", "apikey": api_key},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if r.is_error:
        raise RuntimeError(f"IBM IAM auth failed ({r.status_code}) — check the watsonx API key")
    data = r.json()
    _token_cache[api_key] = (data["access_token"], time.time() + int(data.get("expires_in", 3600)))
    return data["access_token"]


async def watsonx_chat(*, api_key: str, project_id: str, url: str, model_id: str,
                       system_message: str, user_text: str, max_tokens: int = 900) -> str:
    if not api_key or not project_id:
        raise RuntimeError("ALLaM (IBM watsonx) is not configured — set the IBM API key and Project ID in LLM Settings")
    # ALLaM's chat template may not honour a separate system role; merge into a single user turn.
    content = f"{system_message}\n\n{user_text}" if system_message else user_text
    body = {
        "model_id": model_id,
        "project_id": project_id,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": 0.2,
    }
    endpoint = f"{(url or WATSONX_DEFAULT_URL).rstrip('/')}/ml/v1/text/chat"
    async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=10.0)) as client:
        token = await _iam_token(client, api_key)
        r = await client.post(endpoint, params={"version": WATSONX_API_VERSION},
                              headers={"Authorization": f"Bearer {token}"}, json=body)
        if r.status_code == 401:
            _token_cache.pop(api_key, None)
            token = await _iam_token(client, api_key)
            r = await client.post(endpoint, params={"version": WATSONX_API_VERSION},
                                  headers={"Authorization": f"Bearer {token}"}, json=body)
        if r.is_error:
            raise RuntimeError(f"watsonx chat failed: {r.status_code} {r.text[:300]}")
        data = r.json()
    choice = (data.get("choices") or [{}])[0]
    content = choice.get("message", {}).get("content", choice.get("text", ""))
    if isinstance(content, list):
        return "".join(x.get("text", "") for x in content if isinstance(x, dict))
    return str(content)


async def allam_arabic_polish(db, user_message: str, reply: str) -> str | None:
    """Re-render an assistant reply in fluent Arabic via the shared ALLaM credentials.

    Returns None when watsonx is not configured or the call fails (caller keeps original reply)."""
    import base64
    import hashlib
    import os

    from cryptography.fernet import Fernet

    shared = await db.llm_settings.find_one({"_id": "watsonx"}) or {}
    if not shared.get("api_key") or not shared.get("project_id"):
        return None
    try:
        f = Fernet(base64.urlsafe_b64encode(hashlib.sha256(os.environ["JWT_SECRET"].encode()).digest()))
        api_key = f.decrypt(shared["api_key"].encode()).decode()
        out = await watsonx_chat(
            api_key=api_key, project_id=shared["project_id"], url=shared.get("url", ""),
            model_id="sdaia/allam-1-13b-instruct",
            system_message=("أعد صياغة إجابة المساعد التالية باللغة العربية الفصحى بأسلوب واضح ومهني، "
                            "دون إضافة أي معلومات جديدة أو حذف أي أرقام. حافظ على الأرقام والرموز "
                            "والأكواد كما هي، وعلى تنسيق **الغامق** والقوائم التي تبدأ بـ '-'. "
                            "أخرج النص المعاد صياغته فقط دون أي مقدمات."),
            user_text=f"سؤال المستخدم: {user_message}\n\nإجابة المساعد:\n{reply}",
            max_tokens=900)
        return (out or "").strip() or None
    except Exception:
        return None
