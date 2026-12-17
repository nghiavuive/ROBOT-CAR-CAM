# Robot AI Xiaozhi Car Cam (ESP32-S3 + Camera + Motor) + Server Groq

Bộ này biến xe robot Xiaozhi Car của bạn (firmware **`xiaozhi-car-cam`**, có
camera OV2640 + 4 bánh động cơ) thành một robot AI biết **nghe, nhìn, suy
nghĩ, di chuyển và trả lời** bằng tiếng Việt, dùng **Groq API** (miễn phí, rất
nhanh) làm "bộ não", chạy trên chính máy tính của bạn (không cần thuê server).

## Kiến trúc

```
[Micro trên xe] --Wi-Fi--> [Server Python] --API--> [Groq: Whisper STT + Chat LLM]
[Loa trên xe]   <--Wi-Fi-- [Server Python] <--API--  [Microsoft Edge TTS: giọng Việt]
[Camera + Motor] <--MCP (qua WebSocket)--> [Server Python ra lệnh / nhận ảnh]
```

- **Nghe (STT)**: Groq Whisper (`whisper-large-v3-turbo`)
- **Suy nghĩ (Chat)**: Groq (`openai/gpt-oss-120b` — đổi model khác tại `console.groq.com` nếu cần)
- **Nói (TTS)**: Microsoft Edge TTS, giọng tiếng Việt tự nhiên, miễn phí (Groq chưa hỗ trợ tốt giọng Việt nên dùng nguồn này)
- **Điều khiển động cơ & xem camera**: server tự động hỏi xe "bạn làm được gì"
  qua giao thức **MCP**, rồi cho phép Groq LLM gọi thẳng các lệnh đó
  (đi tới/lùi/quay/nhảy múa, chụp ảnh...) khi bạn yêu cầu bằng giọng nói.
  Server **không cần biết trước** tên lệnh — nó tự khám phá từ chính con xe.

File `server/` chứa toàn bộ code server. File `.env` chứa API key và cấu hình.

### Robot làm được gì?

Chỉ cần nói chuyện bình thường, AI sẽ tự quyết định có cần ra lệnh cho xe
không, ví dụ:
- "Chạy tới trước đi" → xe tiến lên
- "Quay một vòng đi" → xe xoay
- "Nhảy múa đi" / "Vui lên nào" → xe nhảy múa / thể hiện cảm xúc
- "Nhìn xem phía trước có gì" / "Chụp ảnh xem nào" → xe chụp ảnh và gửi về
  server để **mô tả lại** bằng lời (đã test thật, dùng model `qwen/qwen3.8-27b`
  của Groq — xem camera miễn phí)
- **Tự nhìn liên tục, không cần hỏi** (tùy chọn, chỉ dùng được khi chạy ở máy
  tính/LAN, KHÔNG chạy được trên Render — xem phần Render bên dưới): bật bằng
  `AUTO_VISION_ENABLED=true` trong `.env` (đã bật sẵn, chụp mỗi
  `AUTO_VISION_INTERVAL_SEC` giây — mặc định 5 giây/lần). Server tự lấy 1
  khung hình từ camera (qua `/stream` có sẵn trên xe) và nhờ AI xem — nếu
  thấy điều gì thú vị/mới (có người, có vật lạ...) thì robot **tự nói ra**,
  không cần bạn yêu cầu; nếu không có gì mới thì im lặng. Tính năng này tự
  tạm dừng trong lúc bạn đang nói chuyện với robot để không bị chen ngang.

### Yêu cầu thêm: FFmpeg

Giọng nói từ Edge TTS trả về dạng MP3, server cần **FFmpeg** để giải mã thành
âm thanh thô trước khi gửi cho xe. Cài một trong hai cách:
- `winget install ffmpeg` (Windows 10/11), hoặc
- Tải tại https://ffmpeg.org/download.html, giải nén, thêm thư mục chứa
  `ffmpeg.exe` vào biến môi trường PATH.

Kiểm tra đã cài đúng bằng cách mở `cmd`, gõ `ffmpeg -version`.

## Bước 1: Nạp firmware gốc cho xe (nếu chưa làm)

Dùng các file `.bat` trong thư mục `xiaozhi-car-windows-flasher/` (xem
`HUONG_DAN_NHANH.txt` ở đó) để nạp firmware mặc định vào ESP32 qua cáp USB.
Sau khi nạp xong, xe sẽ phát Wi-Fi tên `Xiaozhi-XXXX`.

## Bước 2: Cài và chạy server AI trên máy tính

Yêu cầu: đã cài **Python 3.10+** (tick "Add Python to PATH" khi cài).

1. Mở thư mục `ROBOT__XIAOZHI/server/`.
2. Chạy file **`run_server.bat`** (double click). Lần đầu sẽ tự tạo venv và
   cài thư viện, sau đó server khởi động và in ra log như:
   ```
   Xiaozhi AI Server dang chay tai http://0.0.0.0:8765/
   OTA URL de dien vao robot: http://<IP_MAY_TINH>:8765/xiaozhi/ota/
   ```
3. Để máy tính và xe robot luôn nằm **cùng một mạng Wi-Fi**.

### Tìm IP máy tính

Mở `cmd`, gõ `ipconfig`, tìm dòng **IPv4 Address** (ví dụ `192.168.1.10`).
Mở file `.env`, sửa `SERVER_HOST` thành đúng IP đó (chỉ để log hiển thị đẹp,
không bắt buộc — quan trọng là bạn phải nhớ IP này cho bước 3).

## Bước 3: Trỏ robot về server của bạn

1. Xe bật lên, nếu chưa cấu hình Wi-Fi nó sẽ phát ra Wi-Fi `Xiaozhi-XXXX`.
2. Dùng điện thoại/máy tính kết nối vào Wi-Fi đó, mở trình duyệt vào
   `http://192.168.4.1/`.
3. Ở tab **Wi-Fi**: chọn Wi-Fi nhà bạn, nhập mật khẩu, chưa bấm Connect ngay.
4. Chuyển qua tab **Advanced / Nâng cao**, tìm ô **"Custom OTA URL"**, nhập:
   ```
   http://<IP_MAY_TINH>:8765/xiaozhi/ota/
   ```
   (thay `<IP_MAY_TINH>` bằng IP bạn tìm ở Bước 2). Bấm **Save**.
5. Quay lại tab Wi-Fi, bấm **Connect**. Xe sẽ khởi động lại, kết nối vào
   Wi-Fi nhà bạn, rồi tự gọi tới server của bạn để lấy địa chỉ WebSocket.

Nếu mọi thứ đúng, cửa sổ `run_server.bat` sẽ hiện log:
```
OTA check tu thiet bi ... -> cap websocket: ws://192.168.1.10:8765/xiaozhi/v1/
Thiet bi ket noi: Device-Id=...
```

Giờ bạn có thể bấm nút (hoặc gọi từ khóa đánh thức tùy theo bản firmware)
và nói chuyện với robot — nó sẽ nghe, nghĩ và trả lời bằng tiếng Việt!

## Tùy chỉnh

Mở file `ROBOT__XIAOZHI/.env`:
- `GROQ_CHAT_MODEL`: đổi model Groq khác nếu muốn (xem danh sách tại console.groq.com).
- `GROQ_VISION_MODEL`: model Groq dùng để xem ảnh — mặc định đã để sẵn
  `qwen/qwen3.8-27b` (đã test, xem ảnh tốt và miễn phí). Nếu để trống, lệnh
  chụp ảnh vẫn chạy nhưng robot sẽ trả lời xin lỗi vì chưa "xem" được.
- `GROQ_VISION_API_KEY`: API key Groq riêng cho tính năng xem ảnh (để không bị
  dùng chung hạn mức với key nói chuyện/nghe ở trên). Để trống sẽ dùng chung
  `GROQ_API_KEY`.
- `AUTO_VISION_ENABLED` / `AUTO_VISION_INTERVAL_SEC`: bật/tắt và chỉnh tần suất
  (giây) cho tính năng robot tự nhìn camera liên tục và tự bình luận.
- `EDGE_TTS_VOICE`: đổi giọng đọc, ví dụ `vi-VN-NamMinhNeural` (nam).
- `ROBOT_NAME`: đổi tên robot, ảnh hưởng tới câu system prompt trong `config.py`.
- Muốn đổi tính cách/cách trả lời: sửa biến `SYSTEM_PROMPT` trong `server/config.py`.

Server **tự động dò các lệnh robot hỗ trợ** mỗi khi xe kết nối (qua giao thức
MCP) nên không cần sửa code khi firmware xe thay đổi hay thêm lệnh mới — cứ
xem log cửa sổ server, dòng "Thiet bi ho tro N cong cu: ..." để biết robot của
bạn hỗ trợ sẵn những gì.

## Xử lý lỗi thường gặp

- **Robot không kết nối được server (`code=0x71` / `code=113`, hoặc điện
  thoại/máy khác trên cùng Wi-Fi cũng không mở được `http://<IP_MAY_TINH>:8765/...`)**:
  nhiều khả năng router nhà bạn đang bật **AP Isolation / Client Isolation /
  Wireless Isolation** — tính năng này chặn các thiết bị trên cùng Wi-Fi nói
  chuyện với nhau (rất hay gặp ở router nhà mạng, ví dụ VNPT). Vào trang quản
  trị router (thường `http://192.168.1.1`), mục **Wireless/Wi-Fi**, tắt tùy
  chọn có tên gần giống vậy. Nếu không sửa được router, dùng cách triển khai
  **Render** ở dưới để robot kết nối qua Internet, không phụ thuộc Wi-Fi nhà.
  (Việc kiểm tra Firewall Windows và mở cổng `8765` vẫn nên làm trước, nhưng
  không khắc phục được lỗi do router cô lập thiết bị.)
- **Không nghe/không nói được**: xem log cửa sổ server, lỗi thường do API
  key Groq sai/hết hạn, hoặc không có Internet trên máy tính chạy server.
- **Muốn đổi lại OTA URL về mặc định**: vào lại trang cấu hình Wi-Fi của xe,
  xóa nội dung ô "Custom OTA URL" rồi Save.

## Triển khai lên Render (khi Wi-Fi nhà chặn LAN, hoặc muốn robot chạy mọi lúc
mà không cần bật máy tính)

Render chạy server trên Internet công cộng (HTTPS), nên robot kết nối được dù
router nhà có chặn LAN hay không, và không cần máy tính của bạn phải luôn mở.
**Đánh đổi**: tính năng "tự nhìn camera liên tục" (`AUTO_VISION_ENABLED`) sẽ
**không hoạt động** trên Render, vì nó cần server gọi trực tiếp tới địa chỉ
IP nội bộ (`192.168.x.x`) của xe để lấy hình từ `/stream` — Render không thể
với tới mạng LAN nhà bạn. Tính năng **chụp ảnh theo yêu cầu** ("chụp ảnh xem
nào") vẫn hoạt động bình thường, vì lúc đó chính con xe chủ động gửi ảnh lên
server qua Internet.

### Các bước

1. Đẩy code lên Git repo (GitHub/GitLab) — Render cần kéo code từ đó. Thư mục
   quan trọng là `ROBOT__XIAOZHI/server/` (đã có sẵn `Dockerfile`).
2. Vào [render.com](https://render.com) → **New** → **Web Service**.
3. Chọn repo của bạn. Ở mục **Root Directory**, nhập `ROBOT__XIAOZHI/server`
   (hoặc đường dẫn tương ứng trong repo của bạn).
4. **Runtime**: chọn **Docker** (Render sẽ tự nhận ra `Dockerfile` có sẵn).
5. Mục **Environment Variables**, thêm từng biến (copy giá trị từ file `.env`
   hiện tại, **không** upload file `.env` lên Git):
   - `GROQ_API_KEY`
   - `GROQ_STT_MODEL` = `whisper-large-v3-turbo`
   - `GROQ_CHAT_MODEL` = `openai/gpt-oss-120b`
   - `GROQ_VISION_MODEL` = `qwen/qwen3.8-27b`
   - `GROQ_VISION_API_KEY`
   - `AUTO_VISION_ENABLED` = `false` (bắt buộc, vì tính năng này không chạy
     được trên Render — xem giải thích ở trên)
   - `EDGE_TTS_VOICE` = `vi-VN-HoaiMyNeural`
   - `ROBOT_NAME` = `Xiaozhi`
   - (Không cần đặt `SERVER_HOST`/`SERVER_PORT`/`PORT` — Render tự quản lý,
     `server.py` tự đọc biến `PORT` do Render cung cấp.)
6. Chọn gói **Free** (hoặc trả phí nếu muốn robot phản hồi nhanh hơn, vì gói
   Free sẽ "ngủ" sau một thời gian không dùng, lần gọi đầu tiên sẽ chậm).
7. Bấm **Create Web Service**, đợi Render build xong (xem log build để chắc
   không có lỗi `pip install`/Docker).
8. Khi chạy xong, Render cho bạn một địa chỉ dạng
   `https://ten-app-cua-ban.onrender.com`.

### Trỏ robot về server Render

1. Bấm nút **BOOT** trên xe để nó phát lại Wi-Fi cấu hình `Xiaozhi-XXXX`.
2. Kết nối vào Wi-Fi đó, mở `http://192.168.4.1/`.
3. Tab **Advanced**, ô **Custom OTA URL**, nhập:
   ```
   https://ten-app-cua-ban.onrender.com/xiaozhi/ota/
   ```
   (dùng `https://`, không phải `http://`, và không có cổng `:8765` vì Render
   tự xử lý qua cổng 443 chuẩn). Bấm **Save**.
4. Quay lại tab Wi-Fi, chọn Wi-Fi nhà bạn, bấm **Connect**.

Xem log trên Render dashboard (tab **Logs**) để xác nhận robot đã kết nối
(dòng `Thiet bi ket noi: Device-Id=...`), tương tự như khi chạy ở máy tính.
