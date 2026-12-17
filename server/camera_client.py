"""Lay mot khung hinh JPEG tu luong MJPEG ('/stream') ma firmware xiaozhi-car-cam
tu chay tren chinh con robot (web server rieng cua thiet bi, khong lien quan
WebSocket/MCP). Dung de AI 'nhin lien tuc' ma khong can nguoi dung yeu cau chup anh.
"""
import re

import aiohttp

_HEADER_RE = re.compile(rb"Content-Length:\s*(\d+)", re.IGNORECASE)


async def fetch_one_jpeg_frame(device_ip: str, timeout: float = 5.0) -> bytes:
    url = f"http://{device_ip}/stream"
    client_timeout = aiohttp.ClientTimeout(total=timeout)
    async with aiohttp.ClientSession(timeout=client_timeout) as session:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Stream tra ve HTTP {resp.status}")
            reader = resp.content
            header_bytes = await reader.readuntil(b"\r\n\r\n")
            match = _HEADER_RE.search(header_bytes)
            if not match:
                raise RuntimeError("Khong tim thay Content-Length trong luong MJPEG")
            length = int(match.group(1))
            jpeg_bytes = await reader.readexactly(length)
            return jpeg_bytes
