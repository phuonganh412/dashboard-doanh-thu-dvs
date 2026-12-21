# Cài bot dashboard trên máy Windows luôn bật

Làm một lần, mất khoảng 15 phút.

## 1. Cài phần mềm

1. **Python 3.11 trở lên**: tải ở https://www.python.org/downloads/. Khi cài, tick ô **"Add python.exe to PATH"**.
2. **Node.js bản LTS**: tải ở https://nodejs.org/.
3. Mở **Command Prompt** (gõ `cmd` trong Start), chạy:
   ```
   npm install -g vercel
   vercel login
   ```
   Đăng nhập **đúng tài khoản Vercel đang chứa dashboard** (tài khoản dùng trên Mac).

## 2. Chép bot sang máy

Giải nén `bot_windows.zip` vào một thư mục cố định, ví dụ `C:\dashboard_tv`.
Không để trong Downloads hay Desktop, vì dễ bị xoá nhầm.

## 3. Cài bot và đăng nhập Telegram

Mở thư mục `C:\dashboard_tv\bot`, bấm đúp **`setup.bat`**:

1. Script tự cài thư viện (mất 1–2 phút).
2. Nhập `api_id`, rồi `api_hash` (lấy lại ở my.telegram.org). Lúc gõ api_hash không hiện chữ.
3. Nhập số điện thoại dạng `+84…` và mã Telegram gửi về.
4. Chọn nhóm **SHOPEE_NOTIFY**, rồi bấm phím bất kỳ để đóng cửa sổ.

## 4. Chạy bot

Bấm đúp **`start.bat`**. Cửa sổ đen hiện dòng "chạy liên tục, 15 phút một lượt" là đang chạy.
Không tắt cửa sổ này. Thu nhỏ xuống thanh taskbar thì được.

**Khi Windows đã chạy được, phải tắt bot trên Mac**: vào tab "bot dashboard" trên Mac và bấm Ctrl+C.
Không để hai máy cùng chạy.

## 5. Cho máy luôn chạy

- **Không cho máy ngủ:** Settings → System → Power & battery → Screen and sleep → mục Sleep chọn **Never**. Tắt màn hình thì vẫn được.
- **Tự chạy bot sau khi máy khởi động lại** (ví dụ sau Windows Update):
  1. Bấm Win+R, gõ `shell:startup`, Enter.
  2. Chuột phải `start.bat` → Show more options → Create shortcut.
  3. Kéo file shortcut vừa tạo vào thư mục startup vừa mở.

  Bot chỉ tự chạy sau khi có người đăng nhập Windows. Nếu máy khởi động lại rồi dừng ở màn hình đăng nhập thì bot chưa chạy.
- Máy phải có mạng ra được Telegram và Vercel.

## Kiểm tra bot

- Xem cửa sổ đen, hoặc file `C:\dashboard_tv\bot\bot.log`.
- Hoặc mở `cmd` trong thư mục bot, chạy: `.venv\Scripts\python tg_bot.py status`

## Giữ bí mật

`config.json` và `telegram.session` là chìa khoá vào tài khoản Telegram. Không gửi cho ai, không chép ra USB.
Muốn thu hồi quyền: Telegram → Settings → Devices → kết thúc phiên tương ứng.
