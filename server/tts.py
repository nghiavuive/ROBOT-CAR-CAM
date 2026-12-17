"""Chuyen van ban thanh giong noi tieng Viet bang Microsoft Edge TTS (mien phi).

edge-tts chi tra ve audio dang MP3, nen dung ffmpeg (chay ngam qua subprocess)
de decode MP3 -> PCM 16-bit. May chay server can co ffmpeg trong PATH
(https://ffmpeg.org/download.html, hoac "winget install ffmpeg").
"""
import asyncio

import edge_tts

from config import EDGE_TTS_VOICE

_TTS_SAMPLE_RATE = 24000


async def _mp3_to_pcm16(mp3_bytes: bytes) -> bytes:
    proc = await asyncio.create_subprocess_exec(
        "ffmpeg",
        "-loglevel", "error",
        "-i", "pipe:0",
        "-f", "s16le",
        "-ar", str(_TTS_SAMPLE_RATE),
        "-ac", "1",
        "pipe:1",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    pcm, err = await proc.communicate(input=mp3_bytes)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg loi khi decode MP3: {err.decode('utf-8', 'ignore')}")
    return pcm


async def _synthesize_mp3(text: str) -> bytes:
    communicate = edge_tts.Communicate(text, EDGE_TTS_VOICE)
    mp3_chunks = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            mp3_chunks.append(chunk["data"])
    return b"".join(mp3_chunks)


async def synthesize_pcm16(text: str, retries: int = 2) -> tuple[bytes, int]:
    """Tra ve (pcm16_bytes, sample_rate).

    Dich vu Edge TTS thinh thoang dong ket noi giua chung (loi tam thoi,
    thuong do rate limit), nen thu lai mot vai lan truoc khi bao loi that su.
    """
    last_exc = None
    for attempt in range(retries + 1):
        try:
            mp3_bytes = await _synthesize_mp3(text)
            pcm = await _mp3_to_pcm16(mp3_bytes)
            return pcm, _TTS_SAMPLE_RATE
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(0.8 * (attempt + 1))
    raise last_exc
