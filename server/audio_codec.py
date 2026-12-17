"""Ma hoa / giai ma Opus va cac tien ich xu ly am thanh PCM 16-bit.

Goi truc tiep thu vien native libopus qua ctypes (khong qua PyOgg), vi PyOgg
chi phat hanh wheel cho Windows (khong co ban Linux) nen se khong cai duoc
tren Render/Docker. Tren Windows dung file .dll di kem PyOgg da cai san (neu
co) hoac opus.dll trong PATH; tren Linux/Docker dung libopus.so.0 cai qua apt
(xem Dockerfile: libopus0).
"""
import audioop
import ctypes
import ctypes.util
import io
import platform
import wave

from config import CHANNELS, FRAME_BYTES, SAMPLE_RATE

_MAX_FRAME_SAMPLES = 5760  # toi da cho 120ms @ 48kHz, du cho moi truong hop
_MAX_PACKET_BYTES = 4000
OPUS_APPLICATION_AUDIO = 2049


def _load_libopus() -> ctypes.CDLL:
    candidates = []
    if platform.system() == "Windows":
        candidates += ["opus.dll", "libopus-0.dll", "libopus.dll"]
        try:
            import pyogg  # noqa: F401
            import pyogg.opus as _pyogg_opus
            return _pyogg_opus.opus  # type: ignore[attr-defined]
        except Exception:
            pass
    else:
        found = ctypes.util.find_library("opus")
        if found:
            candidates.append(found)
        candidates += ["libopus.so.0", "libopus.so"]

    last_exc = None
    for name in candidates:
        try:
            return ctypes.CDLL(name)
        except OSError as exc:
            last_exc = exc
    raise RuntimeError(
        "Khong tim thay thu vien libopus. Tren Linux hay cai 'libopus0' "
        f"(apt-get install -y libopus0). Loi cuoi: {last_exc}"
    )


_opus = _load_libopus()

_opus.opus_strerror.restype = ctypes.c_char_p
_opus.opus_strerror.argtypes = [ctypes.c_int]

_opus.opus_encoder_create.restype = ctypes.c_void_p
_opus.opus_encoder_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]

_opus.opus_encode.restype = ctypes.c_int32
_opus.opus_encode.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_short), ctypes.c_int,
    ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int32,
]

_opus.opus_decoder_create.restype = ctypes.c_void_p
_opus.opus_decoder_create.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int)]

_opus.opus_decode.restype = ctypes.c_int
_opus.opus_decode.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_ubyte), ctypes.c_int32,
    ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_int,
]


def _check_error(code: int, what: str):
    if code < 0:
        raise RuntimeError(f"{what} loi: {_opus.opus_strerror(code).decode('utf-8', 'ignore')}")


class OpusStreamDecoder:
    """Giai ma cac frame Opus tho (khong co container Ogg) tu thiet bi."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS):
        self.channels = channels
        error = ctypes.c_int()
        self._state = _opus.opus_decoder_create(sample_rate, channels, ctypes.byref(error))
        _check_error(error.value, "opus_decoder_create")
        self._pcm_buf = (ctypes.c_short * (_MAX_FRAME_SAMPLES * channels))()

    def decode(self, opus_bytes: bytes) -> bytes:
        """Tra ve PCM 16-bit little-endian."""
        data = (ctypes.c_ubyte * len(opus_bytes)).from_buffer_copy(opus_bytes)
        num_samples = _opus.opus_decode(
            self._state, data, len(opus_bytes), self._pcm_buf, _MAX_FRAME_SAMPLES, 0
        )
        _check_error(num_samples, "opus_decode")
        return bytes(self._pcm_buf)[: num_samples * self.channels * 2]


class OpusStreamEncoder:
    """Ma hoa PCM 16-bit thanh cac frame Opus tho de gui cho thiet bi."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS):
        self.channels = channels
        error = ctypes.c_int()
        self._state = _opus.opus_encoder_create(
            sample_rate, channels, OPUS_APPLICATION_AUDIO, ctypes.byref(error)
        )
        _check_error(error.value, "opus_encoder_create")
        self._out_buf = (ctypes.c_ubyte * _MAX_PACKET_BYTES)()

    def encode_frame(self, pcm_frame: bytes) -> bytes:
        samples = len(pcm_frame) // 2 // self.channels
        pcm = (ctypes.c_short * (samples * self.channels)).from_buffer_copy(pcm_frame)
        num_bytes = _opus.opus_encode(
            self._state, pcm, samples, self._out_buf, _MAX_PACKET_BYTES
        )
        _check_error(num_bytes, "opus_encode")
        return bytes(self._out_buf[:num_bytes])

    def encode_pcm_to_frames(self, pcm: bytes, frame_bytes: int = FRAME_BYTES):
        """Chia PCM thanh cac frame co do dai co dinh (60ms) va ma hoa tung frame."""
        frames = []
        offset = 0
        total = len(pcm)
        while offset < total:
            chunk = pcm[offset:offset + frame_bytes]
            if len(chunk) < frame_bytes:
                chunk = chunk + b"\x00" * (frame_bytes - len(chunk))
            frames.append(self.encode_frame(chunk))
            offset += frame_bytes
        return frames


def pcm16_to_wav_bytes(pcm: bytes, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def resample_pcm16(pcm: bytes, in_rate: int, out_rate: int, channels: int = CHANNELS) -> bytes:
    if in_rate == out_rate:
        return pcm
    converted, _ = audioop.ratecv(pcm, 2, channels, in_rate, out_rate, None)
    return converted
