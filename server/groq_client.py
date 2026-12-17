"""Goi Groq API de nghe (STT), suy nghi / tra loi (Chat LLM) va xem anh (Vision)."""
import asyncio
import base64

from groq import Groq

from config import (
    GROQ_API_KEY,
    GROQ_CHAT_MODEL,
    GROQ_STT_MODEL,
    GROQ_VISION_API_KEY,
    GROQ_VISION_MODEL,
    SYSTEM_PROMPT,
)

_client = Groq(api_key=GROQ_API_KEY)
# Client rieng cho vision de dung key rieng (tranh dung chung han muc voi chat/STT).
_vision_client = Groq(api_key=GROQ_VISION_API_KEY)


def _transcribe_sync(wav_bytes: bytes) -> str:
    result = _client.audio.transcriptions.create(
        file=("audio.wav", wav_bytes),
        model=GROQ_STT_MODEL,
        language="vi",
        response_format="text",
    )
    text = result if isinstance(result, str) else getattr(result, "text", "")
    return text.strip()


async def transcribe(wav_bytes: bytes) -> str:
    return await asyncio.to_thread(_transcribe_sync, wav_bytes)


def _chat_sync(history: list, tools: list | None):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + history
    kwargs = {}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    completion = _client.chat.completions.create(
        model=GROQ_CHAT_MODEL,
        messages=messages,
        temperature=0.7,
        max_tokens=250,
        **kwargs,
    )
    return completion.choices[0].message


async def chat(history: list) -> str:
    message = await asyncio.to_thread(_chat_sync, history, None)
    return (message.content or "").strip()


async def chat_with_tools(history: list, tools: list | None):
    """Tra ve message goc cua Groq (co the chua tool_calls)."""
    return await asyncio.to_thread(_chat_sync, history, tools)


def _explain_image_sync(jpeg_bytes: bytes, question: str) -> str:
    b64 = base64.b64encode(jpeg_bytes).decode("ascii")
    completion = _vision_client.chat.completions.create(
        model=GROQ_VISION_MODEL,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": (
                    (question or "Mo ta nhung gi ban thay trong anh nay")
                    + ". Tra loi bang tieng Viet, THAT NGAN GON (toi da 2 cau), "
                    "van noi thong thuong, KHONG dung markdown, KHONG dung gach dau dong, "
                    "KHONG in dam, vi cau tra loi se duoc doc thanh tieng."
                )},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            ],
        }],
        temperature=0.5,
        max_tokens=200,
    )
    return (completion.choices[0].message.content or "").strip()


async def explain_image(jpeg_bytes: bytes, question: str) -> str:
    """Tra loi mo ta anh. Neu chua cau hinh GROQ_VISION_MODEL, bao loi ro rang."""
    if not GROQ_VISION_MODEL:
        raise RuntimeError(
            "Chua cau hinh GROQ_VISION_MODEL trong .env nen khong the xem anh."
        )
    return await asyncio.to_thread(_explain_image_sync, jpeg_bytes, question)
