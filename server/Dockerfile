FROM python:3.12-slim

# ffmpeg: giai ma MP3 tu Edge TTS thanh PCM (tts.py)
# libopus0: thu vien native ma hoa/giai ma Opus, goi truc tiep qua ctypes (audio_codec.py)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libopus0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Render tu dat bien PORT; server.py doc bien nay (xem main() trong server.py).
CMD ["python", "server.py"]
