"""Voice endpoints for AI assistants — ElevenLabs STT (Scribe) + TTS,
voice library picker and instant voice cloning (admin)."""
import io
import os
import re

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

DEFAULT_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"  # Rachel — premade, available to every account


def _clean_for_speech(text: str) -> str:
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", text or "")
    t = re.sub(r"^\s*-\s+", "", t, flags=re.MULTILINE)
    return t.strip()


def register(api: APIRouter, db, get_current_user) -> None:
    from elevenlabs.client import AsyncElevenLabs

    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    client = AsyncElevenLabs(api_key=api_key) if api_key else None
    cache = {"voice_id": None}

    def _require_client():
        if not client:
            raise HTTPException(500, "Voice is not configured (missing ELEVENLABS_API_KEY)")

    def _require_admin(user: dict):
        if user.get("role") not in ("admin", "product_admin"):
            raise HTTPException(403, "Admins only")

    async def _voice_id() -> str:
        if cache["voice_id"] is None:
            doc = await db.voice_settings.find_one({"key": "tts_voice"})
            cache["voice_id"] = (doc or {}).get("voice_id") \
                or os.environ.get("ELEVENLABS_VOICE_ID", "") or DEFAULT_VOICE_ID
        return cache["voice_id"]

    async def _tts_bytes(text: str, voice_id: str) -> bytes:
        stream = client.text_to_speech.convert(
            text=text, voice_id=voice_id,
            model_id="eleven_multilingual_v2", output_format="mp3_44100_128")
        audio = b""
        async for chunk in stream:
            audio += chunk
        return audio

    @api.post("/voice/transcribe")
    async def transcribe(audio: UploadFile = File(...),
                         user: dict = Depends(get_current_user)):
        _require_client()
        content = await audio.read()
        if not content:
            raise HTTPException(400, "Empty audio")
        if len(content) > 15 * 1024 * 1024:
            raise HTTPException(400, "Audio too large (max 15 MB)")
        try:
            res = await client.speech_to_text.convert(
                file=io.BytesIO(content), model_id="scribe_v1")
        except Exception as e:
            raise HTTPException(500, f"Transcription failed: {e}")
        text = (getattr(res, "text", "") or "").strip()
        if not text:
            raise HTTPException(400, "Could not detect any speech — please try again")
        return {"text": text}

    @api.post("/voice/tts")
    async def tts(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_client()
        text = _clean_for_speech(body.get("text") or "")
        if not text:
            raise HTTPException(400, "text required")
        try:
            audio = await _tts_bytes(text[:2500], await _voice_id())
        except Exception as e:
            raise HTTPException(500, f"Speech generation failed: {e}")
        return Response(content=audio, media_type="audio/mpeg")

    # ---- Admin: voice library, selection, preview & cloning -----------------
    @api.get("/voice/voices")
    async def list_voices(user: dict = Depends(get_current_user)):
        _require_client()
        _require_admin(user)
        try:
            res = await client.voices.get_all()
        except Exception as e:
            raise HTTPException(500, f"Could not load voices: {e}")
        voices = [{"voice_id": v.voice_id, "name": v.name,
                   "category": getattr(v, "category", "") or ""}
                  for v in res.voices]
        return {"voices": voices, "selected": await _voice_id()}

    @api.post("/voice/select")
    async def select_voice(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_client()
        _require_admin(user)
        voice_id = (body.get("voice_id") or "").strip()
        if not voice_id:
            raise HTTPException(400, "voice_id required")
        await db.voice_settings.update_one(
            {"key": "tts_voice"},
            {"$set": {"key": "tts_voice", "voice_id": voice_id,
                      "name": body.get("name", ""),
                      "updated_by": user.get("email", "")}}, upsert=True)
        cache["voice_id"] = voice_id
        return {"ok": True, "selected": voice_id}

    @api.post("/voice/preview")
    async def preview_voice(body: dict = Body(...), user: dict = Depends(get_current_user)):
        _require_client()
        _require_admin(user)
        voice_id = (body.get("voice_id") or "").strip()
        if not voice_id:
            raise HTTPException(400, "voice_id required")
        text = _clean_for_speech(body.get("text") or
                                 "Hello! I'm your Vaku assistant. This is how I sound.")
        try:
            audio = await _tts_bytes(text[:300], voice_id)
        except Exception as e:
            raise HTTPException(500, f"Preview failed: {e}")
        return Response(content=audio, media_type="audio/mpeg")

    @api.post("/voice/clone")
    async def clone_voice(name: str = Form(...),
                          files: list[UploadFile] = File(...),
                          user: dict = Depends(get_current_user)):
        _require_client()
        _require_admin(user)
        name = name.strip()
        if not name:
            raise HTTPException(400, "Voice name is required")
        if not files:
            raise HTTPException(400, "At least one audio sample is required")
        samples = []
        for f in files:
            content = await f.read()
            if not content:
                continue
            if len(content) > 25 * 1024 * 1024:
                raise HTTPException(400, f"Sample '{f.filename}' too large (max 25 MB)")
            samples.append((f.filename or "sample.mp3", content,
                            f.content_type or "audio/mpeg"))
        if not samples:
            raise HTTPException(400, "All uploaded samples were empty")
        try:
            voice = await client.voices.ivc.create(name=name, files=samples)
        except Exception as e:
            raise HTTPException(500, f"Voice cloning failed: {e}")
        return {"voice_id": voice.voice_id, "name": name}
