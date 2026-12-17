import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
if not GROQ_API_KEY:
    raise RuntimeError(
        "Khong tim thay GROQ_API_KEY. Hay kiem tra file ROBOT__XIAOZHI/.env"
    )

SERVER_HOST = os.environ.get("SERVER_HOST", "0.0.0.0").strip()
SERVER_PORT = int(os.environ.get("SERVER_PORT", "8765"))

GROQ_STT_MODEL = os.environ.get("GROQ_STT_MODEL", "whisper-large-v3-turbo").strip()
GROQ_CHAT_MODEL = os.environ.get("GROQ_CHAT_MODEL", "openai/gpt-oss-120b").strip()
# De trong neu tai khoan Groq chua co model vision. Robot van hoat dong binh
# thuong, chi rieng tinh nang "xem anh" se tra loi xin loi thay vi mo ta that.
GROQ_VISION_MODEL = os.environ.get("GROQ_VISION_MODEL", "").strip()
# API key rieng cho vision (de tach han muc voi key chat/STT chinh). Neu de
# trong se dung chung GROQ_API_KEY o tren.
GROQ_VISION_API_KEY = os.environ.get("GROQ_VISION_API_KEY", "").strip() or GROQ_API_KEY

# Tu dong "nhin" camera lien tuc va chu dong noi khi thay dieu gi do dang chu
# y, khong can cho nguoi dung hoi. Chi hoat dong thuc su khi da co
# GROQ_VISION_MODEL hop le (neu de trong, tinh nang nay tu dong tat, khong ton
# goi API nao ca).
AUTO_VISION_ENABLED = os.environ.get("AUTO_VISION_ENABLED", "false").strip().lower() == "true"
AUTO_VISION_INTERVAL_SEC = float(os.environ.get("AUTO_VISION_INTERVAL_SEC", "8"))
AUTO_VISION_PROMPT = (
    "Day la mot khung hinh tu camera cua robot, chup each nhau vai giay. "
    "Neu co dieu gi do THU VI, BAT THUONG hoac MOI xuat hien (nguoi, vat, "
    "chuyen dong, thay doi ro ret) thi mo ta that ngan gon bang tieng Viet "
    "(1 cau) de robot noi ra. Neu khung hinh binh thuong, trong, hoac giong "
    "het nhung gi vua thay truoc do, chi tra loi dung mot tu: KHONG_CO_GI."
)

EDGE_TTS_VOICE = os.environ.get("EDGE_TTS_VOICE", "vi-VN-HoaiMyNeural").strip()
ROBOT_NAME = os.environ.get("ROBOT_NAME", "Xiaozhi").strip()

SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_DURATION_MS = 60
FRAME_SAMPLES = SAMPLE_RATE * FRAME_DURATION_MS // 1000  # 960 samples
FRAME_BYTES = FRAME_SAMPLES * 2  # 16-bit PCM

SYSTEM_PROMPT = (
    f"Ban la {ROBOT_NAME}, mot robot xe AI nho dang tro chuyen bang giong noi voi chu nhan. "
    "Robot co camera (co the chup anh va mo ta nhung gi thay) va co banh xe dong co "
    "(co the di chuyen, xoay, nhay mua, the hien cam xuc). "
    "CHI goi cong cu chup anh/camera khi chu nhan NOI RO RANG yeu cau nhin/xem/chup "
    "anh (vi du: 'nhin xem co gi', 'chup anh di', 'xem truoc mat co gi'). "
    "TUYET DOI KHONG tu y chup anh trong cac cau chao hoi, tro chuyen, hoi dap binh "
    "thuong khac - chi tra loi bang loi binh thuong. "
    "Khi chu nhan yeu cau di chuyen/xoay/nhay mua/the hien cam xuc, hay goi cong cu dieu khien dong co phu hop. "
    "Tra loi bang tieng Viet, ngan gon (1-3 cau), than thien, vui ve, giong nhu mot nguoi ban nho. "
    "Khong dung dinh dang markdown, khong dung emoji, vi cau tra loi se duoc doc thanh tieng."
)
