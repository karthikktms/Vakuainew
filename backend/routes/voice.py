"""Voice endpoints for AI assistants — ElevenLabs STT (Scribe) + TTS."""
import io
import os
import re

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Body
from fastapi.responses import Response


def _clean_for_speech(text: str) -> str:
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", text or "")
    t = re.sub(r"^\s*-\s+", "", t, flags=re.MULTILINE)
    return t.strip()


def register(api: APIRouter, get_current_user) -> None:
    from elevenlabs.client import AsyncElevenLabs

    api_key = os.environ.get("ELEVENLABS_API_KEY", "")
    client = AsyncElevenLabs(api_key=api_key) if api_key else None
    # Rachel — premade voice available to every account; env override supported.
    cache = {"voice_id": os.environ.get("ELEVENLABS_VOICE_ID", "") or "21m00Tcm4TlvDq8ikWAM"}

    def _require_client():
        if not client:
            raise HTTPException(500, "Voice is not configured (missing ELEVENLABS_API_KEY)")

    async def _voice_id() -> str:
        return cache["voice_id"]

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
            raise HTTPException(502, f"Transcription failed: {e}")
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
        text = text[:2500]
        try:
            stream = client.text_to_speech.convert(
                text=text, voice_id=await _voice_id(),
                model_id="eleven_multilingual_v2", output_format="mp3_44100_128")
            audio = b""
            async for chunk in stream:
                audio += chunk
        except Exception as e:
            raise HTTPException(502, f"Speech generation failed: {e}")
        return Response(content=audio, media_type="audio/mpeg")
