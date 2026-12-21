# Bot cập nhật số Vigame từ Telegram

Script đọc file Excel mà bot **Notification_System** gửi vào nhóm Telegram, rồi ghi số vào `../vercel/data.json` và deploy Vercel.
Nó đọc bằng tài khoản Telegram của mày (thư viện Telethon), vì một bot Telegram thường không đọc được tin do bot khác gửi.

| File bot gửi | Khi nào | Dùng làm |
|---|---|---|
| `SHOPEE_B2C_REPORT_*.xlsx` | nhiều lần trong ngày | số **tạm tính** của hôm nay (lấy bản mới nhất) |
| `SHOPEE_B2C_DETAIL_*.xlsx` | khoảng 8:00 sáng hôm sau | số **chốt** của hôm qua: đơn, thẻ, mệnh giá |

Đã đối chiếu: số trong file DETAIL khớp đúng số chốt của notebook 16 các ngày 04/12, 06/12 và 07/12/2026.
File DETAIL có email và SĐT khách, nên script chỉ lấy số tổng hợp và xoá file sau khi đọc.

## Cài lần đầu

```bash
cd dashboard_tv/bot
.venv/bin/python tg_bot.py setup
```

1. Nhập `api_id` và `api_hash`. Tự tạo ở https://my.telegram.org, mục API development tools.
2. Nhập số điện thoại, mã Telegram gửi về, và mật khẩu 2 lớp nếu có.
3. Script tự tìm nhóm có file `SHOPEE_B2C_*` và lưu lại.

## Chạy

```bash
./start.sh            # chạy liên tục, 15 phút một lượt, giữ Mac không ngủ (Ctrl+C để dừng)
.venv/bin/python tg_bot.py once --no-deploy   # thử một lượt, không deploy
.venv/bin/python tg_bot.py status
```

Mac phải bật và có mạng thì bot mới chạy. Nhật ký ghi ở `bot.log`.

## Số notebook và số bot

- Tháng 12/2026 có **nền** là số notebook đã nhập tay, chốt đến 08/12. Bot chỉ ghi từ 09/12 trở đi. Tổng tháng = nền + các ngày bot ghi.
- Nếu sau này nhập tay lại số notebook cho tháng nào, phải chụp lại nền: `tg_bot.py init-base 2026-12 <ngày chốt>`. Trước khi chụp, data.json không được có số bot sau ngày đó.
- Các phần không có trong file của bot thì vẫn giữ số notebook: tách khách mới / khách cũ, tệp khách, tỷ lệ thanh toán. Bảo hiểm vẫn cập nhật tay.

## File bí mật (không gửi cho ai, không commit)

`config.json` (api_hash), `telegram.session` (phiên đăng nhập Telegram của mày), `state.json`, `inbox/`.
Muốn thu hồi quyền: Telegram → Settings → Devices → kết thúc phiên tương ứng.
