"""Server AI cho xe Xiaozhi Car ESP32 (co camera + dong co): nghe (Groq Whisper)
-> suy nghi (Groq Chat, co the goi cong cu dieu khien dong co/camera qua MCP)
-> noi (Microsoft Edge TTS). Chay duoc ca tren may tinh (LAN) lan tren Render
(Internet) - tu nhan dien qua header X-Forwarded-Proto/Host cua moi request.
"""
import asyncio
import json
import logging
import os
import re
import sys
import time
import uuid

from aiohttp import web, WSMsgType

# Windows cmd mac dinh dung codepage khong phai UTF-8 nen se crash khi in
# tieng Viet co dau. Chuyen console sang UTF-8 truoc khi log bat ky gi.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import camera_client
import groq_client
import tts
from audio_codec import OpusStreamDecoder, OpusStreamEncoder, pcm16_to_wav_bytes, resample_pcm16
from config import (
    AUTO_VISION_ENABLED,
    AUTO_VISION_INTERVAL_SEC,
    AUTO_VISION_PROMPT,
    FRAME_DURATION_MS,
    GROQ_VISION_MODEL,
    SAMPLE_RATE,
    SERVER_HOST,
    SERVER_PORT,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("xiaozhi-server")

MAX_HISTORY_TURNS = 10
MCP_TIMEOUT_SEC = 15
MAX_TOOL_ITERATIONS = 4


def _base_urls(request: web.Request) -> tuple[str, str]:
    """Suy ra (http_base, ws_base) tu chinh request dang xu ly.

    Chay o LAN: Host header la '<ip_may_tinh>:8765', khong co X-Forwarded-Proto
    -> http/ws. Chay tren Render (hoac sau bat ky reverse proxy HTTPS nao):
    Render tu dong dat 'X-Forwarded-Proto: https' va Host la ten mien cong
    khai (khong co port) -> tu dong doi sang https/wss. Nho vay code khong
    can biet truoc dang chay o dau.
    """
    host = request.headers.get("Host", f"{SERVER_HOST}:{SERVER_PORT}")
    proto = request.headers.get("X-Forwarded-Proto", "http").lower()
    http_scheme = "https" if proto == "https" else "http"
    ws_scheme = "wss" if proto == "https" else "ws"
    return f"{http_scheme}://{host}", f"{ws_scheme}://{host}"


async def handle_ota(request: web.Request) -> web.Response:
    """Thiet bi goi endpoint nay khi khoi dong (cau hinh o 'Custom OTA URL').
    Server tra ve dia chi WebSocket cua chinh no de thiet bi ket noi vao."""
    _, ws_base = _base_urls(request)
    ws_url = f"{ws_base}/xiaozhi/v1/"
    body = {
        "websocket": {
            "url": ws_url,
            "token": "",
        },
        "server_time": {
            "timestamp": int(time.time() * 1000),
            "timezone_offset": 7 * 60,
        },
        "firmware": {
            "version": "0.0.0",
            "url": "",
        },
    }
    log.info("OTA check tu thiet bi %s -> cap websocket: %s",
              request.headers.get("Device-Id", "?"), ws_url)
    return web.json_response(body)


async def handle_vision_explain(request: web.Request) -> web.Response:
    """Thiet bi (cong cu self.camera.take_photo) goi endpoint nay, gui kem
    anh JPEG (field 'file') va cau hoi (field 'question') dang multipart."""
    try:
        reader = await request.multipart()
        question = ""
        jpeg_bytes = b""
        async for part in reader:
            if part.name == "question":
                question = (await part.text()).strip()
            elif part.name == "file":
                jpeg_bytes = await part.read(decode=False)
        if not jpeg_bytes:
            return web.json_response({"success": False, "message": "Khong nhan duoc anh"})

        log.info("Nhan anh tu robot de giai thich (%d bytes), cau hoi: %s", len(jpeg_bytes), question)
        result = await groq_client.explain_image(jpeg_bytes, question)
        return web.json_response({"success": True, "result": result})
    except Exception as exc:  # noqa: BLE001
        log.exception("Loi xu ly anh (vision)")
        return web.json_response({"success": False, "message": str(exc)})


def _sanitize_tool_name(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)


def _strip_markdown(text: str) -> str:
    """Xoa cac ky hieu markdown pho bien de khong doc thanh tieng mot cach ky cuc."""
    text = re.sub(r"[*_`#]+", "", text)
    text = re.sub(r"^\s*[-•]\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{2,}", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class Session:
    def __init__(self, ws: web.WebSocketResponse, device_ip: str, vision_url: str):
        self.ws = ws
        self.device_ip = device_ip
        self.vision_url = vision_url
        self.session_id = uuid.uuid4().hex[:8]
        self.decoder = OpusStreamDecoder()
        self.encoder = OpusStreamEncoder()
        self.pcm_buffer = bytearray()
        self.listening = False
        self.history: list[dict] = []
        self.abort_flag = False
        self.busy = False

        self.mcp_next_id = 1
        self.mcp_pending: dict[int, asyncio.Future] = {}
        self.tools: list[dict] = []
        self.tool_name_map: dict[str, str] = {}  # ten rut gon (Groq) -> ten that (MCP)

        self.auto_vision_task: asyncio.Task | None = None
        self.last_vision_comment = ""

    async def send_json(self, payload: dict):
        await self.ws.send_str(json.dumps(payload, ensure_ascii=False))

    async def send_hello(self):
        await self.send_json({
            "type": "hello",
            "transport": "websocket",
            "session_id": self.session_id,
            "audio_params": {
                "format": "opus",
                "sample_rate": SAMPLE_RATE,
                "channels": 1,
                "frame_duration": FRAME_DURATION_MS,
            },
        })
        asyncio.create_task(self.setup_mcp())
        if AUTO_VISION_ENABLED and GROQ_VISION_MODEL:
            self.auto_vision_task = asyncio.create_task(self.auto_vision_loop())

    def stop(self):
        if self.auto_vision_task is not None:
            self.auto_vision_task.cancel()

    # ---------- AI tu dong "nhin" camera lien tuc ----------

    async def auto_vision_loop(self):
        """Dinh ky lay 1 khung hinh tu /stream cua robot, nho Groq vision mo ta,
        va chu dong noi ra neu co dieu gi dang chu y. Tu dong bo qua khi dang
        ban nghe/noi chuyen de khong chen ngang."""
        await asyncio.sleep(AUTO_VISION_INTERVAL_SEC)
        while True:
            try:
                if not self.busy and not self.listening:
                    frame = await camera_client.fetch_one_jpeg_frame(self.device_ip)
                    comment = await groq_client.explain_image(frame, AUTO_VISION_PROMPT)
                    comment = comment.strip()
                    if comment and "KHONG_CO_GI" not in comment.upper() and comment != self.last_vision_comment:
                        self.last_vision_comment = comment
                        if not self.busy and not self.listening:
                            self.busy = True
                            try:
                                log.info("[%s] (tu dong nhin thay) %s", self.session_id, comment)
                                await self.speak(comment)
                            finally:
                                self.busy = False
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.debug("[%s] Auto-vision tam thoi loi: %s", self.session_id, exc)
            await asyncio.sleep(AUTO_VISION_INTERVAL_SEC)

    # ---------- MCP (dieu khien dong co / camera tren thiet bi) ----------

    async def mcp_request(self, method: str, params: dict, timeout: float = MCP_TIMEOUT_SEC):
        req_id = self.mcp_next_id
        self.mcp_next_id += 1
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self.mcp_pending[req_id] = future
        await self.send_json({
            "type": "mcp",
            "session_id": self.session_id,
            "payload": {"jsonrpc": "2.0", "method": method, "params": params, "id": req_id},
        })
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self.mcp_pending.pop(req_id, None)

    async def setup_mcp(self):
        try:
            await self.mcp_request("initialize", {
                "capabilities": {
                    "vision": {"url": self.vision_url, "token": ""},
                },
            })

            tools = []
            cursor = ""
            while True:
                result = await self.mcp_request("tools/list", {"cursor": cursor})
                page = result.get("tools", [])
                tools.extend(page)
                cursor = result.get("nextCursor") or ""
                if not cursor:
                    break

            self.tools = []
            self.tool_name_map = {}
            for tool in tools:
                real_name = tool.get("name")
                if not real_name:
                    continue
                short_name = _sanitize_tool_name(real_name)
                self.tool_name_map[short_name] = real_name
                self.tools.append({
                    "type": "function",
                    "function": {
                        "name": short_name,
                        "description": tool.get("description", ""),
                        "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                    },
                })
            log.info("[%s] Thiet bi ho tro %d cong cu: %s",
                      self.session_id, len(self.tools), ", ".join(self.tool_name_map.values()))
        except Exception:  # noqa: BLE001
            log.exception("[%s] Khong lay duoc danh sach cong cu MCP cua thiet bi", self.session_id)

    async def handle_mcp_message(self, data: dict):
        payload = data.get("payload") or {}
        req_id = payload.get("id")
        if req_id is not None and req_id in self.mcp_pending:
            future = self.mcp_pending[req_id]
            if not future.done():
                if "error" in payload:
                    future.set_exception(RuntimeError(payload["error"].get("message", "MCP error")))
                else:
                    future.set_result(payload.get("result", {}))

    async def call_device_tool(self, short_name: str, arguments: dict) -> str:
        real_name = self.tool_name_map.get(short_name, short_name)
        try:
            result = await self.mcp_request("tools/call", {"name": real_name, "arguments": arguments})
            content = result.get("content") or []
            texts = [c.get("text", "") for c in content if isinstance(c, dict)]
            return " ".join(t for t in texts if t) or "ok"
        except Exception as exc:  # noqa: BLE001
            log.warning("[%s] Loi goi cong cu %s: %s", self.session_id, real_name, exc)
            return f"loi: {exc}"

    # ---------- Luong hoi thoai ----------

    async def handle_listen(self, data: dict):
        state = data.get("state")
        if state == "start":
            self.pcm_buffer.clear()
            self.listening = True
            self.abort_flag = False
        elif state == "stop":
            self.listening = False
            asyncio.create_task(self.process_utterance())
        elif state == "detect":
            pass

    async def handle_text(self, raw: str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            log.warning("JSON khong hop le: %s", raw)
            return
        msg_type = data.get("type")
        if msg_type == "listen":
            await self.handle_listen(data)
        elif msg_type == "abort":
            self.abort_flag = True
            log.info("[%s] Thiet bi yeu cau huy (abort)", self.session_id)
        elif msg_type == "mcp":
            await self.handle_mcp_message(data)
        else:
            log.debug("[%s] Bo qua tin nhan type=%s", self.session_id, msg_type)

    async def handle_binary(self, data: bytes):
        if not self.listening:
            return
        try:
            pcm = self.decoder.decode(data)
        except Exception as exc:  # noqa: BLE001
            log.warning("[%s] Loi decode Opus: %s", self.session_id, exc)
            return
        self.pcm_buffer.extend(pcm)

    async def think(self, user_text: str) -> str:
        """Chay vong lap chat + goi cong cu (dieu khien dong co / camera) neu can."""
        self.history.append({"role": "user", "content": user_text})
        self.history = self.history[-MAX_HISTORY_TURNS * 2:]

        reply_text = ""
        for _ in range(MAX_TOOL_ITERATIONS):
            message = await groq_client.chat_with_tools(self.history, self.tools)
            tool_calls = getattr(message, "tool_calls", None)
            if not tool_calls:
                reply_text = (message.content or "").strip()
                self.history.append({"role": "assistant", "content": reply_text})
                break

            self.history.append({
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [tc.model_dump() for tc in tool_calls],
            })
            for tc in tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                log.info("[%s] Goi cong cu: %s(%s)", self.session_id, tc.function.name, args)
                result_text = await self.call_device_tool(tc.function.name, args)
                self.history.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_text,
                })
        else:
            reply_text = "Xin loi, minh hoi roi ren mot chut, ban noi lai duoc khong?"

        return reply_text

    async def process_utterance(self):
        if self.busy or not self.pcm_buffer:
            return
        self.busy = True
        try:
            pcm = bytes(self.pcm_buffer)
            self.pcm_buffer.clear()

            wav_bytes = pcm16_to_wav_bytes(pcm)
            user_text = await groq_client.transcribe(wav_bytes)
            if not user_text:
                log.info("[%s] Khong nghe ro, bo qua.", self.session_id)
                return
            log.info("[%s] >> %s", self.session_id, user_text)
            await self.send_json({"type": "stt", "text": user_text})

            if self.abort_flag:
                return

            reply_text = await self.think(user_text)
            log.info("[%s] << %s", self.session_id, reply_text)

            if self.abort_flag or not reply_text:
                return

            await self.speak(reply_text)
        except Exception:  # noqa: BLE001
            log.exception("[%s] Loi xu ly cau noi", self.session_id)
        finally:
            self.busy = False

    async def speak(self, text: str):
        text = _strip_markdown(text)
        await self.send_json({"type": "tts", "state": "start"})
        await self.send_json({"type": "tts", "state": "sentence_start", "text": text})
        try:
            pcm, rate = await tts.synthesize_pcm16(text)
            pcm16k = resample_pcm16(pcm, rate, SAMPLE_RATE)
            frames = self.encoder.encode_pcm_to_frames(pcm16k)
            for frame in frames:
                if self.abort_flag:
                    break
                await self.ws.send_bytes(frame)
                await asyncio.sleep(FRAME_DURATION_MS / 1000 * 0.9)
        except Exception:  # noqa: BLE001
            log.exception("[%s] Loi tong hop giong noi (TTS)", self.session_id)
        finally:
            await self.send_json({"type": "tts", "state": "stop"})


async def handle_websocket(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse(max_msg_size=0)
    await ws.prepare(request)

    device_id = request.headers.get("Device-Id", "unknown")
    device_ip = request.remote
    http_base, _ = _base_urls(request)
    vision_url = f"{http_base}/api/vision/explain"
    log.info("Thiet bi ket noi: Device-Id=%s tu IP=%s", device_id, device_ip)

    session = Session(ws, device_ip, vision_url)

    try:
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                data = json.loads(msg.data)
                if data.get("type") == "hello":
                    await session.send_hello()
                else:
                    await session.handle_text(msg.data)
            elif msg.type == WSMsgType.BINARY:
                await session.handle_binary(msg.data)
            elif msg.type == WSMsgType.ERROR:
                log.warning("WebSocket loi: %s", ws.exception())
    finally:
        session.stop()

    log.info("Thiet bi ngat ket noi: Device-Id=%s", device_id)
    return ws


def build_app() -> web.Application:
    app = web.Application()
    app.router.add_route("*", "/xiaozhi/ota/", handle_ota)
    app.router.add_get("/xiaozhi/v1/", handle_websocket)
    app.router.add_post("/api/vision/explain", handle_vision_explain)
    return app


def main():
    # Render (va hau het cac dich vu cloud) tu dat bien moi truong PORT va yeu
    # cau app lang nghe dung cong do. Chay o may tinh thi dung SERVER_PORT trong .env.
    port = int(os.environ.get("PORT", SERVER_PORT))
    app = build_app()
    log.info("=" * 60)
    log.info("Xiaozhi AI Server dang lang nghe tren cong %s", port)
    log.info("Dia chi tham khao trong .env (SERVER_HOST): %s", SERVER_HOST)
    log.info("OTA URL de dien vao robot (chay LAN): http://<IP_MAY_TINH_CUA_BAN>:%s/xiaozhi/ota/", port)
    log.info("(Neu chay tren Render, dung dia chi https://<ten-mien>.onrender.com/xiaozhi/ota/)")
    log.info("=" * 60)
    # Luon bind 0.0.0.0 de robot (LAN) hoac Render (cloud) ket noi duoc.
    web.run_app(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
